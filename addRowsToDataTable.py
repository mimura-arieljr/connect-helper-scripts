import boto3
from botocore.exceptions import ClientError

# ── AWS CONFIG ────────────────────────────────────────────────────────────────
INSTANCE_ID  = "9e051220-c92f-45cc-bfaa-410eef581028" 
AWS_REGION   = "ap-southeast-2"
AWS_PROFILE  = "contacx-dev"
# ─────────────────────────────────────────────────────────────────────────────


# ── TABLE CONFIG ──────────────────────────────────────────────────────────────
TABLE_ID = "044b9514-e6a0-4777-86d9-c6f0b87a2869" 

# The primary key attribute(s) for this table.
# Most tables have a single primary key, but Connect supports composite keys.
# List the attribute name(s) in order, matching your table schema exactly.
PRIMARY_KEY_ATTRIBUTES = ["queue_id"]   # e.g. ["queue_id"] or ["region", "queue_name"]
# ─────────────────────────────────────────────────────────────────────────────

# ── ROWS TO INSERT ────────────────────────────────────────────────────────────
# Each dict must include all primary key attributes (matching PRIMARY_KEY_ATTRIBUTES above)
# plus any non-primary attributes defined in your table schema.
# All values must be strings — Connect Data Tables only support string values.
#
# Structure:
# {
#     "queue_id": "C001",          ← primary key attribute(s)
#     "queue_arn":   "arn:aws:...",   ← non-primary attributes
#     "queue_name":        "gold",
# }
# ─────────────────────────────────────────────────────────────────────────────
ROWS = [
    {
        "queue_id": "C001",
        "queue_arn": "arn:aws:connect:ap-southeast-2:123456789012:instance/xxx/queue/yyy",
        "queue_name": "gold",
    },
    {
        "queue_id": "C002",
        "queue_arn": "arn:aws:connect:ap-southeast-2:123456789012:instance/xxx/queue/zzz",
        "queue_name": "silver",
    },
]
# ─────────────────────────────────────────────────────────────────────────────


def get_client(service):
    session = boto3.Session(profile_name=AWS_PROFILE, region_name=AWS_REGION)
    return session.client(service)


def build_primary_values(row_def):
    """Build the PrimaryValues list from a row dict based on PRIMARY_KEY_ATTRIBUTES."""
    return [
        {"AttributeName": attr, "Value": row_def[attr]}
        for attr in PRIMARY_KEY_ATTRIBUTES
    ]


def build_attributes(row_def):
    """Build the non-primary Attributes dict from a row dict."""
    return {
        k: v for k, v in row_def.items()
        if k not in PRIMARY_KEY_ATTRIBUTES
    }


def get_probe_attribute(row_def):
    """
    Return the first non-primary attribute name to use as the AttributeName
    probe in BatchDescribeDataTableValues. Any attribute works since we only
    care about the Found flag in the response, not the actual returned value.
    """
    for k in row_def:
        if k not in PRIMARY_KEY_ATTRIBUTES:
            return k
    # Fallback: if the row has no non-primary attributes, reuse the first primary key.
    return PRIMARY_KEY_ATTRIBUTES[0]


def check_existing_rows(connect, row_defs):
    """
    Use BatchDescribeDataTableValues to check which rows already exist.
    Returns a set of primary-value tuples for rows that already exist.

    The API requires each Values entry to have:
      - PrimaryValues: list of {AttributeName, Value} for the primary key(s)
      - AttributeName: any valid non-primary attribute name (we only read Found)
    """
    existing = set()
    if not row_defs:
        return existing

    try:
        values_to_describe = [
            {
                "PrimaryValues": build_primary_values(row),
                "AttributeName": get_probe_attribute(row),
            }
            for row in row_defs
        ]
        resp = connect.batch_describe_data_table_value(
            InstanceId=INSTANCE_ID,
            DataTableId=TABLE_ID,
            Values=values_to_describe,
        )
        for item in resp.get("Values", []):
            if item.get("Found"):
                pk_tuple = tuple(
                    pv["Value"] for pv in item.get("PrimaryValues", [])
                )
                existing.add(pk_tuple)
    except ClientError as e:
        print(f"[WARN] Could not pre-check existing rows: {e.response['Error']['Message']}")
        print("       Proceeding without duplicate check — existing rows may cause errors.\n")

    return existing


def primary_key_tuple(row_def):
    """Return a hashable tuple of the primary key values for a row."""
    return tuple(row_def[attr] for attr in PRIMARY_KEY_ATTRIBUTES)


def main():
    connect = get_client("connect")

    print(f"\nTarget instance  : {INSTANCE_ID}")
    print(f"Table ID         : {TABLE_ID}")
    print(f"Primary key(s)   : {PRIMARY_KEY_ATTRIBUTES}")
    print(f"Rows to insert   : {len(ROWS)}\n")

    # ── Validate rows have all required primary key fields ────────────────────
    valid_rows = []
    for i, row in enumerate(ROWS):
        missing = [pk for pk in PRIMARY_KEY_ATTRIBUTES if pk not in row]
        if missing:
            print(f"  [ERROR] Row {i+1} is missing primary key field(s): {missing}. Skipping.")
        else:
            valid_rows.append(row)

    if not valid_rows:
        print("\nNo valid rows to insert.")
        return

    # ── Check which rows already exist ───────────────────────────────────────
    print("Checking for existing rows...")
    existing_keys = check_existing_rows(connect, valid_rows)
    print(f"Found {len(existing_keys)} row(s) that already exist.\n")
    print("-" * 60)

    rows_to_insert = []
    skipped = 0

    for row in valid_rows:
        pk = primary_key_tuple(row)
        pk_display = ", ".join(f"{k}='{v}'" for k, v in zip(PRIMARY_KEY_ATTRIBUTES, pk))
        if pk in existing_keys:
            print(f"  [SKIP]  {pk_display} already exists — skipping.")
            skipped += 1
        else:
            rows_to_insert.append(row)

    if not rows_to_insert:
        print("-" * 60)
        print(f"\nDone.  Created: 0  |  Skipped: {skipped}  |  Errors: {len(ROWS) - len(valid_rows)}\n")
        return

    # ── Build the batch create payload ───────────────────────────────────────
    values_payload = [
        {
            "PrimaryValues": build_primary_values(row),
            "Attributes":    build_attributes(row),
        }
        for row in rows_to_insert
    ]

    # ── Call BatchCreateDataTableValues ──────────────────────────────────────
    created = 0
    errors  = len(ROWS) - len(valid_rows)   # already-invalid rows

    try:
        resp = connect.batch_create_data_table_value(
            InstanceId=INSTANCE_ID,
            DataTableId=TABLE_ID,
            Values=values_payload,
        )

        for success in resp.get("CreatedValues", []):
            pk_vals = [pv["Value"] for pv in success.get("PrimaryValues", [])]
            pk_display = ", ".join(
                f"{k}='{v}'" for k, v in zip(PRIMARY_KEY_ATTRIBUTES, pk_vals)
            )
            print(f"  [OK]    Created row: {pk_display}")
            created += 1

        for failure in resp.get("FailedValues", []):
            pk_vals = [pv["Value"] for pv in failure.get("PrimaryValues", [])]
            pk_display = ", ".join(
                f"{k}='{v}'" for k, v in zip(PRIMARY_KEY_ATTRIBUTES, pk_vals)
            )
            err_msg = failure.get("Error", {}).get("Message", "Unknown error")
            print(f"  [ERROR] Row {pk_display} — {err_msg}")
            errors += 1

    except ClientError as e:
        print(f"  [ERROR] Batch create failed: {e.response['Error']['Message']}")
        errors += len(rows_to_insert)

    print("-" * 60)
    print(f"\nDone.  Created: {created}  |  Skipped: {skipped}  |  Errors: {errors}\n")


if __name__ == "__main__":
    main()
# ==============================================================================
# Amazon Connect 'whisper_mapping' Data Table Ingestion & Sync Script
# ------------------------------------------------------------------------------
# Loads the local Queue -> Whisper mapping, self-heals by creating the table
# and any missing schema attributes, and reconciles the Connect table with
# local data using safe batch operations.
#
# Adding a column later is non-destructive: append it to DATA_ATTRIBUTES and
# re-run. The attribute is created on the existing table and backfilled.
#
# Credentials come from AWS_PROFILE by default. If that profile's SSO token is
# missing/expired, this falls back to the standard AWS environment variables:
#   export AWS_ACCESS_KEY_ID=... AWS_SECRET_ACCESS_KEY=... AWS_SESSION_TOKEN=...
# ==============================================================================

import os
import sys
import boto3
from botocore.exceptions import (
    ClientError,
    NoCredentialsError,
    ProfileNotFound,
    SSOTokenLoadError,
    TokenRetrievalError,
)

# ── AWS CONFIG ────────────────────────────────────────────────────────────────
INSTANCE_ID  = "4b98940b-8017-410d-9d2d-450e7d94c286"
AWS_REGION   = "ap-southeast-2"
AWS_PROFILE  = "maurice-blackburn-nonprod"
# ─────────────────────────────────────────────────────────────────────────────

# ── TABLE CONFIG ──────────────────────────────────────────────────────────────
TABLE_NAME = "whisper_mapping"
TABLE_DESCRIPTION = "Maps Connect queues to their agent whisper flow message"

PRIMARY_ATTRIBUTE = "Queue"
# Non-primary columns written to the table, in schema order.
DATA_ATTRIBUTES = ["Whisper"]

DRY_RUN = False          # True = print the planned changes without writing to AWS
# ─────────────────────────────────────────────────────────────────────────────

# ── WHISPER MAPPING DATA ─────────────────────────────────────────────────────
# NOTE: "IB_REC_OTHERENQUIRY" appeared twice in the source list with two
# different Whisper values ("Other Enquiry" and "Reception Other Enquiry").
# Per direction, the second occurrence was renamed to Queue "REC_All" so both
# rows can coexist under the unique Queue primary key.
WHISPER_DATA = [
    {"Queue": "NOROUTING", "Whisper": "N/A"},
    {"Queue": "IB_CST_ABUSE", "Whisper": "Abuse"},
    {"Queue": "IB_CST_COMCARE", "Whisper": "Comcare"},
    {"Queue": "IB_CST_DUST", "Whisper": "Dust"},
    {"Queue": "IB_CST_EILS", "Whisper": "EILS (Needs to say EELS)"},
    {"Queue": "IB_CST_INJURIES", "Whisper": "Injuries"},
    {"Queue": "IB_CST_UNION_INJURIES", "Whisper": "Union Injuries"},
    {"Queue": "IB_CST_MEDNEG", "Whisper": "Medical Negligence"},
    {"Queue": "IB_REC_OTHERENQUIRY", "Whisper": "Other Enquiry"},
    {"Queue": "IB_CST_PARTNERSHIPS", "Whisper": "Partnerships"},
    {"Queue": "IB_CST_SUPER", "Whisper": "Super"},
    {"Queue": "IB_CST_UNION_WILLS", "Whisper": "Union Wills"},
    {"Queue": "IB_CST_WILLS", "Whisper": "Wills"},
    {"Queue": "LC_EXISTING_CLIENT", "Whisper": "N/A"},
    {"Queue": "LC_NEW_ENQUIRY", "Whisper": "N/A"},
    {"Queue": "IB_REC_NSW", "Whisper": "Need to be office name"},
    {"Queue": "OB_CST_VM", "Whisper": "N/A"},
    {"Queue": "OB_REC_VM", "Whisper": "N/A"},
    {"Queue": "IB_REC_QLD", "Whisper": "Need to be office name"},
    {"Queue": "REC_All", "Whisper": "Other Enquiry"},
    {"Queue": "IB_REC_CA", "Whisper": "Class Action"},
    {"Queue": "IB_REC_VIC", "Whisper": "Need to be office name"},
]
# ─────────────────────────────────────────────────────────────────────────────


def build_records(raw_data):
    """
    Validates the raw whisper data and returns {queue: {"Whisper": ...}}.
    Exits if a record is unusable or a primary key is duplicated.
    """
    records = {}
    errors = []

    for entry in raw_data:
        if not isinstance(entry, dict):
            errors.append(f"Non-dict record: {entry!r}")
            continue

        queue = (entry.get(PRIMARY_ATTRIBUTE) or "").strip()
        whisper = (entry.get("Whisper") or "").strip()

        if not queue:
            errors.append(f"Record with Whisper '{whisper or '?'}' has no {PRIMARY_ATTRIBUTE}.")
            continue
        if queue in records:
            errors.append(
                f"Duplicate {PRIMARY_ATTRIBUTE} '{queue}': "
                f"'{records[queue]['Whisper']}' and '{whisper}'."
            )
            continue

        records[queue] = {"Whisper": whisper}

    if errors:
        print("[ERROR] Source data problems:")
        for err in errors:
            print(f"  - {err}")
        sys.exit(1)

    return records


def get_client(service):
    """
    Builds a boto3 client using AWS_PROFILE. Falls back to AWS_ACCESS_KEY_ID /
    AWS_SECRET_ACCESS_KEY / AWS_SESSION_TOKEN env vars if the profile's SSO
    token is missing/expired (e.g. "Error loading SSO Token: Token for
    <profile> does not exist") or the profile isn't configured at all.
    """
    try:
        session = boto3.Session(profile_name=AWS_PROFILE, region_name=AWS_REGION)
        session.get_credentials().get_frozen_credentials()
    except (ProfileNotFound, SSOTokenLoadError, TokenRetrievalError, NoCredentialsError, AttributeError) as e:
        print(f"[WARN] Could not use AWS profile '{AWS_PROFILE}' ({e}); falling back to AWS_* environment variables.")
        if not os.environ.get("AWS_ACCESS_KEY_ID") or not os.environ.get("AWS_SECRET_ACCESS_KEY"):
            print("[ERROR] AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY not set in environment. Cannot authenticate.")
            sys.exit(1)
        session = boto3.Session(
            aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
            aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
            aws_session_token=os.environ.get("AWS_SESSION_TOKEN"),
            region_name=AWS_REGION,
        )
    return session.client(service)


def find_data_table_by_name(connect, instance_id, table_name):
    """Lists data tables to find one matching table_name."""
    paginator = connect.get_paginator("list_data_tables")
    for page in paginator.paginate(InstanceId=instance_id):
        for table in page.get("DataTableSummaryList", []):
            if table.get("Name") == table_name:
                return table.get("Id")
    return None


def create_mapping_table(connect, instance_id, table_name):
    """Creates a new Amazon Connect data table."""
    try:
        resp = connect.create_data_table(
            InstanceId=instance_id,
            Name=table_name,
            Description=TABLE_DESCRIPTION,
            ValueLockLevel="NONE",
            TimeZone="Australia/Melbourne",
            Status="PUBLISHED"
        )
        table_id = resp.get("Id")
        print(f"Created table '{table_name}' with ID: {table_id}")
        return table_id
    except ClientError as e:
        print(f"[ERROR] Failed to create data table: {e.response['Error']['Message']}")
        raise e


def ensure_table_attributes(connect, instance_id, table_id):
    """Ensures all required attributes exist in the table schema."""
    existing_attrs = []
    try:
        resp = connect.list_data_table_attributes(
            InstanceId=instance_id,
            DataTableId=table_id
        )
        existing_attrs = [attr.get("Name") for attr in resp.get("Attributes", [])]
    except ClientError as e:
        print(f"[WARN] Could not retrieve existing attributes: {e.response['Error']['Message']}")

    required_attrs = [{"Name": PRIMARY_ATTRIBUTE, "ValueType": "TEXT", "Primary": True}]
    required_attrs += [
        {"Name": name, "ValueType": "TEXT", "Primary": False}
        for name in DATA_ATTRIBUTES
    ]

    for attr_def in required_attrs:
        name = attr_def["Name"]
        if name in existing_attrs:
            print(f"  Attribute '{name}' already exists.")
        else:
            print(f"  Creating attribute '{name}'...")
            try:
                connect.create_data_table_attribute(
                    InstanceId=instance_id,
                    DataTableId=table_id,
                    Name=name,
                    ValueType=attr_def["ValueType"],
                    Primary=attr_def["Primary"]
                )
                print(f"    [OK] Created attribute '{name}'")
            except ClientError as e:
                print(f"    [ERROR] Failed to create attribute '{name}': {e.response['Error']['Message']}")
                raise e


def get_existing_table_values(connect, instance_id, table_id):
    """
    Lists all values in the data table and builds a nested structure:
    {
        "IB_CST_ABUSE": {
            "Whisper": {
                "Value": "Abuse",
                "LockVersion": { ... }
            }
        }
    }
    """
    existing_records = {}
    paginator = connect.get_paginator("list_data_table_values")
    try:
        for page in paginator.paginate(InstanceId=instance_id, DataTableId=table_id):
            for item in page.get("Values", []):
                p_vals = item.get("PrimaryValues", [])
                if not p_vals:
                    continue
                # Assuming the first primary value is the Queue
                queue = p_vals[0].get("Value")
                attr_name = item.get("AttributeName")
                val = item.get("Value")
                lock = item.get("LockVersion")

                if queue not in existing_records:
                    existing_records[queue] = {}

                existing_records[queue][attr_name] = {
                    "Value": val,
                    "LockVersion": lock
                }
    except ClientError as e:
        print(f"[WARN] Error listing existing table values: {e.response['Error']['Message']}")
    return existing_records


def delete_records(connect, instance_id, table_id, to_delete):
    """Deletes cell values from the data table."""
    if not to_delete:
        return

    # batch_delete_data_table_value takes up to 25 items
    batch_size = 25
    for i in range(0, len(to_delete), batch_size):
        batch = to_delete[i:i + batch_size]
        delete_payload = [
            {
                "PrimaryValues": [{"AttributeName": PRIMARY_ATTRIBUTE, "Value": item[PRIMARY_ATTRIBUTE]}],
                "AttributeName": item["AttributeName"],
                "LockVersion": item["LockVersion"]
            }
            for item in batch
        ]
        try:
            resp = connect.batch_delete_data_table_value(
                InstanceId=instance_id,
                DataTableId=table_id,
                Values=delete_payload
            )
            successful = len(resp.get("Successful", []))
            failed = len(resp.get("Failed", []))
            print(f"  Batch deleted: {successful} successful, {failed} failed.")
            for failure in resp.get("Failed", []):
                pk_val = failure["PrimaryValues"][0]["Value"]
                attr = failure.get("AttributeName")
                err = failure.get("Message", "Unknown error")
                print(f"    [ERROR] Failed to delete cell '{pk_val}' / '{attr}': {err}")
        except ClientError as e:
            print(f"  [ERROR] Failed batch delete: {e.response['Error']['Message']}")


def create_records(connect, instance_id, table_id, to_create):
    """Creates cell values in the data table."""
    if not to_create:
        return

    # batch_create_data_table_value takes up to 25 items
    batch_size = 25
    for i in range(0, len(to_create), batch_size):
        batch = to_create[i:i + batch_size]
        create_payload = [
            {
                "PrimaryValues": [{"AttributeName": PRIMARY_ATTRIBUTE, "Value": item[PRIMARY_ATTRIBUTE]}],
                "AttributeName": item["AttributeName"],
                "Value": item["Value"]
            }
            for item in batch
        ]
        try:
            resp = connect.batch_create_data_table_value(
                InstanceId=instance_id,
                DataTableId=table_id,
                Values=create_payload
            )
            successful = len(resp.get("Successful", []))
            failed = len(resp.get("Failed", []))
            print(f"  Batch created: {successful} successful, {failed} failed.")
            for failure in resp.get("Failed", []):
                pk_val = failure["PrimaryValues"][0]["Value"]
                attr = failure.get("AttributeName")
                err = failure.get("Message", "Unknown error")
                print(f"    [ERROR] Failed to create cell '{pk_val}' / '{attr}': {err}")
        except ClientError as e:
            print(f"  [ERROR] Failed batch create: {e.response['Error']['Message']}")


def main():
    print(f"AWS Profile : {AWS_PROFILE}")
    print(f"AWS Region  : {AWS_REGION}")
    print(f"Instance ID : {INSTANCE_ID}")
    print(f"Table Name  : {TABLE_NAME}")
    print(f"Dry run     : {DRY_RUN}")

    # 1. Validate local data
    records = build_records(WHISPER_DATA)
    print(f"\nTotal structured unique rows locally: {len(records)}")

    # 2. Setup AWS Client
    connect = get_client("connect")

    # 3. Resolve table ID
    print(f"\nSearching for existing data table '{TABLE_NAME}'...")
    table_id = find_data_table_by_name(connect, INSTANCE_ID, TABLE_NAME)
    if table_id:
        print(f"Found existing data table. ID: {table_id}")
    else:
        print(f"Table '{TABLE_NAME}' not found. Initiating creation...")
        if DRY_RUN:
            print("[DRY RUN] Would create the table and its attributes, then write all rows.")
            return
        table_id = create_mapping_table(connect, INSTANCE_ID, TABLE_NAME)

    # 4. Ensure correct schema attributes
    print("Checking and ensuring table schema attributes...")
    if DRY_RUN:
        print("[DRY RUN] Skipping attribute creation.")
    else:
        ensure_table_attributes(connect, INSTANCE_ID, table_id)

    # 5. Fetch existing values and lock versions
    print("Querying existing records from Amazon Connect...")
    existing_records = get_existing_table_values(connect, INSTANCE_ID, table_id)
    print(f"Found {len(existing_records)} unique primary key records stored.")

    # 6. Separate into inserts and deletes
    to_create = []
    to_delete = []

    # Local-to-Remote Reconciliation
    for queue, local_data in records.items():
        existing_cols = existing_records.get(queue, {})

        for attr_name in DATA_ATTRIBUTES:
            local_val = local_data[attr_name]

            if attr_name in existing_cols:
                existing_cell = existing_cols[attr_name]
                if existing_cell["Value"] != local_val:
                    # Value changed! Delete and recreate cell
                    to_delete.append({
                        PRIMARY_ATTRIBUTE: queue,
                        "AttributeName": attr_name,
                        "LockVersion": existing_cell["LockVersion"]
                    })
                    to_create.append({
                        PRIMARY_ATTRIBUTE: queue,
                        "AttributeName": attr_name,
                        "Value": local_val
                    })
            else:
                # New cell! Create it
                to_create.append({
                    PRIMARY_ATTRIBUTE: queue,
                    "AttributeName": attr_name,
                    "Value": local_val
                })

        # Drop cells belonging to columns we no longer manage.
        for attr_name, cell_data in existing_cols.items():
            if attr_name not in DATA_ATTRIBUTES and attr_name != PRIMARY_ATTRIBUTE:
                print(f"  [CLEANUP] Obsolete column '{attr_name}' on '{queue}'. Preparing for deletion.")
                to_delete.append({
                    PRIMARY_ATTRIBUTE: queue,
                    "AttributeName": attr_name,
                    "LockVersion": cell_data["LockVersion"]
                })

    # Remote-to-Local Cleanup (for obsolete primary keys)
    for queue, existing_cols in existing_records.items():
        if queue not in records:
            print(f"  [CLEANUP] Record '{queue}' is obsolete. Preparing for deletion.")
            for attr_name, cell_data in existing_cols.items():
                to_delete.append({
                    PRIMARY_ATTRIBUTE: queue,
                    "AttributeName": attr_name,
                    "LockVersion": cell_data["LockVersion"]
                })

    print(f"\nPlanned changes: {len(to_delete)} cell deletion(s), {len(to_create)} cell creation(s).")

    if DRY_RUN:
        print("[DRY RUN] No changes were sent to Amazon Connect.")
        return

    # 7. Execute batch changes
    if to_delete:
        print(f"Reconciling {len(to_delete)} modified or obsolete attributes (deleting)...")
        delete_records(connect, INSTANCE_ID, table_id, to_delete)

    if to_create:
        print(f"Ingesting {len(to_create)} new or modified attributes (creating)...")
        create_records(connect, INSTANCE_ID, table_id, to_create)

    print("\n[SUCCESS] Ingestion and setup complete!")


if __name__ == "__main__":
    main()

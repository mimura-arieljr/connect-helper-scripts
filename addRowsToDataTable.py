# ==============================================================================
# Amazon Connect 'reception_mapping' Data Table Ingestion & Sync Script
# ------------------------------------------------------------------------------
# Loads pre-cleansed office records (System Number, Office, Queue, Queue_Arn),
# derives the matching Hours of Operation name for each office and resolves its
# ID live from the instance, self-heals by creating the table and any missing
# schema attributes, and reconciles the Connect table with local data using safe
# batch operations.
#
# Adding a column later is non-destructive: append it to DATA_ATTRIBUTES and
# re-run. The attribute is created on the existing table and backfilled.
#
# The source data below is already cleansed and grouped: offices sharing a
# number arrive pre-joined with " & " (e.g. "Maroochydore & Gympie"), and the
# System Number is used verbatim as the primary key.
#
# Credentials come from AWS_PROFILE by default. If that profile's SSO token is
# missing/expired, this falls back to the standard AWS environment variables:
#   export AWS_ACCESS_KEY_ID=... AWS_SECRET_ACCESS_KEY=... AWS_SESSION_TOKEN=...
# ==============================================================================

import os
import re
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
TABLE_NAME = "reception_mapping"
TABLE_DESCRIPTION = "Reception phone numbers, offices, queues, and hours of operation"

PRIMARY_ATTRIBUTE = "System Number"
# Non-primary columns written to the table, in schema order.
DATA_ATTRIBUTES = ["Office", "Queue", "Queue_Arn", "HoOp", "HoOp_Id"]

DRY_RUN = False          # True = print the planned changes without writing to AWS
# ─────────────────────────────────────────────────────────────────────────────

# ── HOURS OF OPERATION MAPPING ────────────────────────────────────────────────
# HoOp values are derived from the office name, matching the naming scheme in
# createHoursOfOperation.py: non-alphanumeric runs collapse to one underscore,
# then "_OperatingHours" is appended. Offices bundled under a shared number
# ("A & B") resolve to the FIRST office listed.
HOOP_SUFFIX = "_OperatingHours"
# ─────────────────────────────────────────────────────────────────────────────

# ── OFFICE DATA ──────────────────────────────────────────────────────────────
OFFICES_DATA = [
    {"System Number": "+61283481105", "Office": "Reservoir", "Queue": "VIC_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/0d939c09-72ec-4701-a66f-f07bee79412a"},
    {"System Number": "+61291643109", "Office": "Sydney", "Queue": "NSW_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/22a15b41-c9ca-4b5b-b656-0ccb3d1241ef"},
    {"System Number": "+61291644046", "Office": "Darwin", "Queue": "QLD_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/cfaa61a1-194f-483d-b269-2f4e6e690fe1"},
    {"System Number": "0261205013", "Office": "Parramatta", "Queue": "NSW_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/22a15b41-c9ca-4b5b-b656-0ccb3d1241ef"},
    {"System Number": "0350184000", "Office": "Mildura", "Queue": "VIC_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/0d939c09-72ec-4701-a66f-f07bee79412a"},
    {"System Number": "0351748633", "Office": "Traralgon", "Queue": "VIC_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/0d939c09-72ec-4701-a66f-f07bee79412a"},
    {"System Number": "0352211152", "Office": "Geelong", "Queue": "VIC_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/0d939c09-72ec-4701-a66f-f07bee79412a"},
    {"System Number": "0354444969", "Office": "Bendigo", "Queue": "VIC_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/0d939c09-72ec-4701-a66f-f07bee79412a"},
    {"System Number": "0357201500", "Office": "Wangaratta", "Queue": "VIC_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/0d939c09-72ec-4701-a66f-f07bee79412a"},
    {"System Number": "0383141200", "Office": "Craigieburn", "Queue": "VIC_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/0d939c09-72ec-4701-a66f-f07bee79412a"},
    {"System Number": "0394317500", "Office": "Greensborough", "Queue": "VIC_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/0d939c09-72ec-4701-a66f-f07bee79412a"},
    {"System Number": "0396052700", "Office": "Melbourne", "Queue": "VIC_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/0d939c09-72ec-4701-a66f-f07bee79412a"},
    {"System Number": "0397846100", "Office": "Frankston", "Queue": "VIC_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/0d939c09-72ec-4701-a66f-f07bee79412a"},
    {"System Number": "0397940403", "Office": "Dandenong", "Queue": "VIC_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/0d939c09-72ec-4701-a66f-f07bee79412a"},
    {"System Number": "0398768555", "Office": "Ringwood", "Queue": "VIC_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/0d939c09-72ec-4701-a66f-f07bee79412a"},
    {"System Number": "0730160300", "Office": "Brisbane", "Queue": "QLD_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/cfaa61a1-194f-483d-b269-2f4e6e690fe1"},
    {"System Number": "0732807100", "Office": "Ipswich", "Queue": "QLD_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/cfaa61a1-194f-483d-b269-2f4e6e690fe1"},
    {"System Number": "0734904700", "Office": "Chermside (Brisbane North) (North Lakes)", "Queue": "QLD_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/cfaa61a1-194f-483d-b269-2f4e6e690fe1"},
    {"System Number": "0738097400", "Office": "Browns Plains", "Queue": "QLD_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/cfaa61a1-194f-483d-b269-2f4e6e690fe1"},
    {"System Number": "0740513233", "Office": "Cairns", "Queue": "QLD_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/cfaa61a1-194f-483d-b269-2f4e6e690fe1"},
    {"System Number": "0741111900", "Office": "Bundaberg", "Queue": "QLD_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/cfaa61a1-194f-483d-b269-2f4e6e690fe1"},
    {"System Number": "0746461000", "Office": "Toowoomba", "Queue": "QLD_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/cfaa61a1-194f-483d-b269-2f4e6e690fe1"},
    {"System Number": "0747729600", "Office": "Townsville", "Queue": "QLD_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/cfaa61a1-194f-483d-b269-2f4e6e690fe1"},
    {"System Number": "0749607400", "Office": "Mackay", "Queue": "QLD_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/cfaa61a1-194f-483d-b269-2f4e6e690fe1"},
    {"System Number": "0749993800", "Office": "Rockhampton", "Queue": "QLD_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/cfaa61a1-194f-483d-b269-2f4e6e690fe1"},
    {"System Number": "0753160900", "Office": "North Lakes (Brisbane North)", "Queue": "QLD_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/cfaa61a1-194f-483d-b269-2f4e6e690fe1"},
    {"System Number": "0754308700", "Office": "Maroochydore & Gympie", "Queue": "QLD_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/cfaa61a1-194f-483d-b269-2f4e6e690fe1"},
    {"System Number": "0755611300", "Office": "Palm Beach (Gold Coast) & Southport (Gold Coast)", "Queue": "QLD_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/cfaa61a1-194f-483d-b269-2f4e6e690fe1"},
    {"System Number": "0862204300", "Office": "Perth", "Queue": "VIC_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/0d939c09-72ec-4701-a66f-f07bee79412a"},
    {"System Number": "0871092700", "Office": "Adelaide", "Queue": "VIC_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/0d939c09-72ec-4701-a66f-f07bee79412a"},
    {"System Number": "0893311120", "Office": "Hamilton Hill", "Queue": "VIC_Reception", "Queue_Arn": "arn:aws:connect:ap-southeast-2:881862422520:instance/4b98940b-8017-410d-9d2d-450e7d94c286/queue/0d939c09-72ec-4701-a66f-f07bee79412a"},
]
# ─────────────────────────────────────────────────────────────────────────────


def derive_hoop_name(office_name):
    """
    Derives the Hours of Operation name for an office.
    Offices sharing a number arrive joined with ' & '; the first one wins.
      'Cairns'                      -> 'Cairns_OperatingHours'
      'Maroochydore & Gympie'       -> 'Maroochydore_OperatingHours'
      'Palm Beach (Gold Coast) & …' -> 'Palm_Beach_Gold_Coast_OperatingHours'
    """
    primary_office = (office_name or "").split("&")[0].strip()
    slug = re.sub(r"[^A-Za-z0-9]+", "_", primary_office).strip("_")
    if not slug:
        return ""
    return f"{slug}{HOOP_SUFFIX}"


def build_records(raw_data):
    """
    Validates the raw office data and returns
    {system_number: {"Office": ..., "Queue": ..., "Queue_Arn": ..., "HoOp": ...}}.
    Exits if a record is unusable or a primary key is duplicated.
    """
    records = {}
    errors = []

    for entry in raw_data:
        if not isinstance(entry, dict):
            errors.append(f"Non-dict record: {entry!r}")
            continue

        system_number = (entry.get(PRIMARY_ATTRIBUTE) or "").strip()
        office = (entry.get("Office") or "").strip()

        if not system_number:
            errors.append(f"Record for office '{office or '?'}' has no {PRIMARY_ATTRIBUTE}.")
            continue
        if not office:
            errors.append(f"Record '{system_number}' has no Office name.")
            continue
        if system_number in records:
            errors.append(
                f"Duplicate {PRIMARY_ATTRIBUTE} '{system_number}': "
                f"'{records[system_number]['Office']}' and '{office}'."
            )
            continue

        hoop = derive_hoop_name(office)
        if not hoop:
            errors.append(f"Record '{system_number}' produced an empty HoOp name from '{office}'.")
            continue

        records[system_number] = {
            "Office": office,
            "Queue": (entry.get("Queue") or "").strip(),
            "Queue_Arn": (entry.get("Queue_Arn") or "").strip(),
            "HoOp": hoop,
            # Filled in by resolve_hoop_ids() from the live instance.
            "HoOp_Id": None,
        }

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


def resolve_hoop_ids(connect, instance_id, records):
    """
    Looks up the live Hours of Operation profiles and fills each record's HoOp_Id
    from its HoOp name. IDs are read from the instance rather than hardcoded, so
    they cannot drift if a profile is ever recreated.

    Exits if any name is unresolved, so we never write a dangling reference.
    """
    try:
        name_to_id = {}
        paginator = connect.get_paginator("list_hours_of_operations")
        for page in paginator.paginate(InstanceId=instance_id):
            for summary in page.get("HoursOfOperationSummaryList", []):
                name_to_id[summary.get("Name")] = summary.get("Id")
    except ClientError as e:
        print(f"[ERROR] Could not list Hours of Operation: {e.response['Error']['Message']}")
        print("        HoOp_Id cannot be resolved without this call. Aborting.")
        sys.exit(1)

    missing = sorted({
        (data["HoOp"], data["Office"])
        for data in records.values()
        if data["HoOp"] not in name_to_id
    })
    if missing:
        print(f"[ERROR] {len(missing)} HoOp value(s) do not match any Hours of Operation on this instance:")
        for hoop, office in missing:
            print(f"  - '{hoop}' (from office '{office}')")
        print("        Run createHoursOfOperation.py first, or fix the mapping.")
        sys.exit(1)

    for data in records.values():
        data["HoOp_Id"] = name_to_id[data["HoOp"]]

    print(f"  [OK] Resolved {len(records)} HoOp names to Hours of Operation IDs.")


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
        "0738097400": {
            "Office": {
                "Value": "Browns Plains",
                "LockVersion": { ... }
            },
            "HoOp": {
                "Value": "Browns_Plains_OperatingHours",
                "LockVersion": { ... }
            },
            ...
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
                # Assuming the first primary value is the System Number
                system_number = p_vals[0].get("Value")
                attr_name = item.get("AttributeName")
                val = item.get("Value")
                lock = item.get("LockVersion")

                if system_number not in existing_records:
                    existing_records[system_number] = {}

                existing_records[system_number][attr_name] = {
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

    # 1. Validate local data and derive HoOp values
    records = build_records(OFFICES_DATA)
    print(f"\nTotal structured unique rows locally: {len(records)}")

    # 2. Setup AWS Client
    connect = get_client("connect")

    # 3. Resolve each HoOp name to its live Hours of Operation ID
    print("Resolving HoOp names against the instance...")
    resolve_hoop_ids(connect, INSTANCE_ID, records)
    for sys_num, data in sorted(records.items()):
        print(f"  {sys_num:14s} {data['Office'][:42]:42s} -> {data['HoOp'][:50]:50s} {data['HoOp_Id']}")

    # 4. Resolve table ID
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

    # 5. Ensure correct schema attributes
    print("Checking and ensuring table schema attributes...")
    if DRY_RUN:
        print("[DRY RUN] Skipping attribute creation.")
    else:
        ensure_table_attributes(connect, INSTANCE_ID, table_id)

    # 6. Fetch existing values and lock versions
    print("Querying existing records from Amazon Connect...")
    existing_records = get_existing_table_values(connect, INSTANCE_ID, table_id)
    print(f"Found {len(existing_records)} unique primary key records stored.")

    # 7. Separate into inserts and deletes
    to_create = []
    to_delete = []

    # Local-to-Remote Reconciliation
    for sys_num, local_data in records.items():
        existing_cols = existing_records.get(sys_num, {})

        for attr_name in DATA_ATTRIBUTES:
            local_val = local_data[attr_name]

            if attr_name in existing_cols:
                existing_cell = existing_cols[attr_name]
                if existing_cell["Value"] != local_val:
                    # Value changed! Delete and recreate cell
                    to_delete.append({
                        PRIMARY_ATTRIBUTE: sys_num,
                        "AttributeName": attr_name,
                        "LockVersion": existing_cell["LockVersion"]
                    })
                    to_create.append({
                        PRIMARY_ATTRIBUTE: sys_num,
                        "AttributeName": attr_name,
                        "Value": local_val
                    })
            else:
                # New cell! Create it
                to_create.append({
                    PRIMARY_ATTRIBUTE: sys_num,
                    "AttributeName": attr_name,
                    "Value": local_val
                })

        # Drop cells belonging to columns we no longer manage (e.g. a legacy
        # 'Open Hours' left over from an earlier schema).
        for attr_name, cell_data in existing_cols.items():
            if attr_name not in DATA_ATTRIBUTES and attr_name != PRIMARY_ATTRIBUTE:
                print(f"  [CLEANUP] Obsolete column '{attr_name}' on '{sys_num}'. Preparing for deletion.")
                to_delete.append({
                    PRIMARY_ATTRIBUTE: sys_num,
                    "AttributeName": attr_name,
                    "LockVersion": cell_data["LockVersion"]
                })

    # Remote-to-Local Cleanup (for obsolete primary keys)
    for sys_num, existing_cols in existing_records.items():
        if sys_num not in records:
            print(f"  [CLEANUP] Record '{sys_num}' is obsolete. Preparing for deletion.")
            for attr_name, cell_data in existing_cols.items():
                to_delete.append({
                    PRIMARY_ATTRIBUTE: sys_num,
                    "AttributeName": attr_name,
                    "LockVersion": cell_data["LockVersion"]
                })

    print(f"\nPlanned changes: {len(to_delete)} cell deletion(s), {len(to_create)} cell creation(s).")

    if DRY_RUN:
        print("[DRY RUN] No changes were sent to Amazon Connect.")
        return

    # 8. Execute batch changes
    if to_delete:
        print(f"Reconciling {len(to_delete)} modified or obsolete attributes (deleting)...")
        delete_records(connect, INSTANCE_ID, table_id, to_delete)

    if to_create:
        print(f"Ingesting {len(to_create)} new or modified attributes (creating)...")
        create_records(connect, INSTANCE_ID, table_id, to_create)

    print("\n[SUCCESS] Ingestion and setup complete!")


if __name__ == "__main__":
    main()

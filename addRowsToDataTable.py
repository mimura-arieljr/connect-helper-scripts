# ==============================================================================
# Amazon Connect 'reception_numbers' Data Table Ingestion & Sync Script
# ------------------------------------------------------------------------------
# Cleanses and deduplicates raw office numbers (formatting them like 0747729600),
# self-heals by creating the table and its schema attributes if they are missing,
# and reconciles the Connect table with local data using safe batch operations.
# ==============================================================================

import boto3
import re
from botocore.exceptions import ClientError

# ── AWS CONFIG ────────────────────────────────────────────────────────────────
INSTANCE_ID  = "4b98940b-8017-410d-9d2d-450e7d94c286" 
AWS_REGION   = "ap-southeast-2"
AWS_PROFILE  = "maurice-blackburn-nonprod"

# ─────────────────────────────────────────────────────────────────────────────

# ── TABLE CONFIG ──────────────────────────────────────────────────────────────
TABLE_NAME = "reception_numbers"
TABLE_DESCRIPTION = "Reception phone numbers, offices, queues, and open hours"
# ─────────────────────────────────────────────────────────────────────────────

# ── RAW OFFICE DATA ──────────────────────────────────────────────────────────
RAW_OFFICES_DATA = [
    {"Office": "Browns Plains", "Number": "(07) 3809 7400", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Cairns", "Number": "(07) 4051 3233", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Darwin", "Number": "(08) 8914 2300", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (NT Time)"},
    {"Office": "Mackay", "Number": "(07) 4960 7400", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Maroochydore", "Number": "(07) 5430 8700", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Adelaide", "Number": "(08) 7109 2700", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (SA Time)"},
    {"Office": "Bendigo", "Number": "(03) 5444 4969", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Craigieburn", "Number": "(03) 8314 1200", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Dandenong", "Number": "(03) 9794 0403", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Frankston", "Number": "(03) 9784 6100", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Geelong", "Number": "(03) 5221 1152", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Hamilton Hill", "Number": "(08) 9331 1120", "Queue": "VIC_Reception", "Open Hours": "9:00am - 5:00pm (WA Time)"},
    {"Office": "Melbourne", "Number": "(03) 9605 2700", "Queue": "VIC_Reception", "Open Hours": "8:30am-5:30pm (VIC Time)"},
    {"Office": "Mildura", "Number": "(03) 5018 4000", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Perth", "Number": "(08) 6220 4300", "Queue": "VIC_Reception", "Open Hours": "9:00am - 5:00pm (WA Time)"},
    {"Office": "Reservoir", "Number": "(03) 9462 2608", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Ringwood", "Number": "(03) 9876 8555", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Sunshine", "Number": "(03) 9310 2966", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Traralgon", "Number": "(03) 5174 8633", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Wangaratta", "Number": "(03) 5720 1500", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Greensborough", "Number": "(03) 9431 7500", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Brisbane", "Number": "(07) 3016 0300", "Queue": "QLD_Reception", "Open Hours": "8:00am-5:30pm (QLD Time)"},
    {"Office": "Bundaberg", "Number": "(07) 4111 1900", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Chermside (Brisbane North) (North Lakes)", "Number": "(07) 3490 4700", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Gympie", "Number": "(07) 5430 8700", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Ipswich", "Number": "(07) 3280 7100", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "North Lakes (Brisbane North)", "Number": "(07) 5316 0900", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Palm Beach (Gold Coast)", "Number": "(07) 5561 1300", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Southport (Gold Coast)", "Number": "(07) 5561 1300", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Toowoomba", "Number": "(07) 4646 1000", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Rockhampton", "Number": "(07) 4999 3800", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Sydney", "Number": "(02) 9261 1488", "Queue": "SYD_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Parramatta", "Number": "(02) 6120 5013", "Queue": "SYD_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Townsville", "Number": "(07) 4772 9600", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"}
]

def cleanse_number(number_str):
    """Remove parentheses, spaces, and non-digit characters from the phone number."""
    if number_str is None:
        return ""
    if not isinstance(number_str, str):
        number_str = str(number_str)
    if not number_str:
        return ""
    return re.sub(r"\D", "", number_str)

def group_offices_by_number(raw_data):
    """
    Groups raw offices data by their cleansed phone numbers.
    Concatenates office names with " & " when they share the same number.
    Returns a dictionary of cleansed_number -> {Office, Queue, Open Hours}
    """
    if not raw_data:
        return {}
    grouped = {}
    for entry in raw_data:
        if not isinstance(entry, dict):
            continue
        cleansed = cleanse_number(entry.get("Number") or "")
        if not cleansed:
            continue
        
        office_name = (entry.get("Office") or "").strip()
        queue = (entry.get("Queue") or "").strip()
        open_hours = (entry.get("Open Hours") or "").strip()
        
        if cleansed in grouped:
            existing_offices = grouped[cleansed]["Office"].split(" & ")
            if office_name not in existing_offices:
                if grouped[cleansed]["Office"]:
                    grouped[cleansed]["Office"] = grouped[cleansed]["Office"] + " & " + office_name
                else:
                    grouped[cleansed]["Office"] = office_name
        else:
            grouped[cleansed] = {
                "Office": office_name,
                "Queue": queue,
                "Open Hours": open_hours
            }
    return grouped

def get_client(service):
    import os
    if os.environ.get("AWS_ACCESS_KEY_ID") or os.environ.get("AWS_CONTAINER_CREDENTIALS_RELATIVE_URI") or os.environ.get("AWS_WEB_IDENTITY_TOKEN_FILE"):
        # Prioritize exported environment variables or IAM role credentials
        session = boto3.Session(region_name=AWS_REGION)
    else:
        try:
            session = boto3.Session(profile_name=AWS_PROFILE, region_name=AWS_REGION)
        except Exception:
            session = boto3.Session(region_name=AWS_REGION)
    return session.client(service)

def find_data_table_by_name(connect, instance_id, table_name):
    """Lists data tables to find one matching table_name."""
    paginator = connect.get_paginator("list_data_tables")
    for page in paginator.paginate(InstanceId=instance_id):
        for table in page.get("DataTableSummaryList", []):
            if table.get("Name") == table_name:
                return table.get("Id")
    return None

def create_reception_numbers_table(connect, instance_id, table_name):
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
    """Ensures all 4 required attributes exist in the table schema."""
    existing_attrs = []
    try:
        resp = connect.list_data_table_attributes(
            InstanceId=instance_id,
            DataTableId=table_id
        )
        existing_attrs = [attr.get("Name") for attr in resp.get("Attributes", [])]
    except ClientError as e:
        print(f"[WARN] Could not retrieve existing attributes: {e.response['Error']['Message']}")

    required_attrs = [
        {"Name": "System Number", "ValueType": "TEXT", "Primary": True},
        {"Name": "Office", "ValueType": "TEXT", "Primary": False},
        {"Name": "Queue", "ValueType": "TEXT", "Primary": False},
        {"Name": "Open Hours", "ValueType": "TEXT", "Primary": False}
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
            "Queue": {
                "Value": "QLD_Reception",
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
                # Assuming the first primary value is 'System Number'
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
                "PrimaryValues": [{"AttributeName": "System Number", "Value": item["System Number"]}],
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
                "PrimaryValues": [{"AttributeName": "System Number", "Value": item["System Number"]}],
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

    # 1. Standardizing and grouping records
    grouped_records = group_offices_by_number(RAW_OFFICES_DATA)
    print(f"Total structured unique rows locally: {len(grouped_records)}")

    # 2. Setup AWS Client
    connect = get_client("connect")

    # 3. Resolve table ID
    print(f"Searching for existing data table '{TABLE_NAME}'...")
    table_id = find_data_table_by_name(connect, INSTANCE_ID, TABLE_NAME)
    if table_id:
        print(f"Found existing data table. ID: {table_id}")
    else:
        print(f"Table '{TABLE_NAME}' not found. Initiating creation...")
        table_id = create_reception_numbers_table(connect, INSTANCE_ID, TABLE_NAME)

    # 4. Ensure correct schema attributes
    print("Checking and ensuring table schema attributes...")
    ensure_table_attributes(connect, INSTANCE_ID, table_id)

    # 5. Fetch existing values and lock versions
    print("Querying existing records from Amazon Connect...")
    existing_records = get_existing_table_values(connect, INSTANCE_ID, table_id)
    print(f"Found {len(existing_records)} unique primary key records stored.")

    # 6. Separate into inserts and updates
    to_create = []
    to_delete = []

    # Local-to-Remote Reconciliation
    for sys_num, local_data in grouped_records.items():
        existing_cols = existing_records.get(sys_num, {})
        
        for attr_name in ["Office", "Queue", "Open Hours"]:
            local_val = local_data[attr_name]
            
            if attr_name in existing_cols:
                existing_cell = existing_cols[attr_name]
                if existing_cell["Value"] != local_val:
                    # Value changed! Delete and recreate cell
                    to_delete.append({
                        "System Number": sys_num,
                        "AttributeName": attr_name,
                        "LockVersion": existing_cell["LockVersion"]
                    })
                    to_create.append({
                        "System Number": sys_num,
                        "AttributeName": attr_name,
                        "Value": local_val
                    })
            else:
                # New cell! Create it
                to_create.append({
                    "System Number": sys_num,
                    "AttributeName": attr_name,
                    "Value": local_val
                })

    # Remote-to-Local Cleanup (for obsolete primary keys)
    for sys_num, existing_cols in existing_records.items():
        if sys_num not in grouped_records:
            print(f"  [CLEANUP] Record '{sys_num}' is obsolete. Preparing for deletion.")
            for attr_name, cell_data in existing_cols.items():
                to_delete.append({
                    "System Number": sys_num,
                    "AttributeName": attr_name,
                    "LockVersion": cell_data["LockVersion"]
                })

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

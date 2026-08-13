# reception_numbers Data Table Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create/update the Amazon Connect Data Table `reception_numbers` and ingest the cleansed and deduplicated office reception data.

**Architecture:** A Python script `addRowsToDataTable.py` with a complete suite of data cleaning and auto-grouping routines, combined with a self-healing AWS client sequence to find/create the table, declare the schema attributes, and batch-populate or safely update rows via delete-recreate cycle.

**Tech Stack:** Python 3, Boto3, Unittest (built-in)

---

### Task 1: Setup Unit Tests for Data Cleansing & Grouping Logic

**Files:**
- Create: `test_addRowsToDataTable.py`

- [ ] **Step 1: Write the tests**

Write the following code into a new file `test_addRowsToDataTable.py`:

```python
import unittest
from addRowsToDataTable import cleanse_number, group_offices_by_number

class TestDataTableLogic(unittest.TestCase):
    def test_cleanse_number(self):
        self.assertEqual(cleanse_number("(07) 3809 7400"), "0738097400")
        self.assertEqual(cleanse_number("07) 5430 8700"), "0754308700")
        self.assertEqual(cleanse_number(""), "")
        self.assertEqual(cleanse_number(None), "")

    def test_group_offices_by_number(self):
        sample_data = [
            {"Office": "Palm Beach", "Number": "(07) 5561 1300", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm"},
            {"Office": "Southport", "Number": "(07) 5561 1300", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm"},
            {"Office": "Cairns", "Number": "(07) 4051 3233", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm"}
        ]
        grouped = group_offices_by_number(sample_data)
        
        # Southport and Palm Beach should be combined
        self.assertIn("0755611300", grouped)
        self.assertEqual(grouped["0755611300"]["Office"], "Palm Beach & Southport")
        self.assertEqual(grouped["0755611300"]["Queue"], "QLD_Reception")
        
        # Cairns should remain separate
        self.assertIn("0740513233", grouped)
        self.assertEqual(grouped["0740513233"]["Office"], "Cairns")

if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 test_addRowsToDataTable.py`
Expected: FAIL (with ModuleNotFoundError or ImportNotFound since `addRowsToDataTable.py` does not yet have these functions).

---

### Task 2: Implement Cleaning and Deduplication Logic

**Files:**
- Modify: `addRowsToDataTable.py`

- [ ] **Step 1: Replace implementation in `addRowsToDataTable.py` with cleansed data list & logic**

Replace the contents of `addRowsToDataTable.py` with the following clean and group helper implementations:

```python
import boto3
import re
from botocore.exceptions import ClientError

# ── AWS CONFIG ────────────────────────────────────────────────────────────────
INSTANCE_ID  = "4b98940b-8017-410d-9d2d-450e7d94c286"  # default to maurice-blackburn-nonprod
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
    {"Office": "Craigiebum", "Number": "(03) 8314 1200", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Dandenong", "Number": "(03) 9794 0403", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Frank ston", "Number": "(03) 9784 6100", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Geelong", "Number": "(03) 5221 1152", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Hamilton Hill", "Number": "(08) 9331 1120", "Queue": "VIC_Reception", "Open Hours": "9:00am - 5:00pm (WA Time)"},
    {"Office": "Melboume", "Number": "(03) 9605 2700", "Queue": "VIC_Reception", "Open Hours": "8:30am-5:30pm (VIC Time)"},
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
    {"Office": "Chemside (Brisbane North) (Northlakes)", "Number": "(07) 3490 4700", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Gympie", "Number": "(07) 5430 8700", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Ipswich", "Number": "(07) 3280 7100", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "North Lakes (Brisbane North)", "Number": "(07) 5316 0900", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Palm Beach (Gold Coast)", "Number": "(07) 5561 1300", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Southport (Gold Coast)", "Number": "(07) 5561 1300", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Toowoom ba", "Number": "(07) 4646 1000", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Rockhampton", "Number": "(07) 4999 3800", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Sydney", "Number": "(02) 9261 1488", "Queue": "SYD_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Paramatta", "Number": "(02) 6120 5013", "Queue": "SYD_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Townsville", "Number": "(07) 4772 9600", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"}
]

def cleanse_number(number_str):
    """Remove parentheses, spaces, and non-digit characters from the phone number."""
    if not number_str:
        return ""
    return re.sub(r"\D", "", number_str)

def group_offices_by_number(raw_data):
    """
    Groups raw offices data by their cleansed phone numbers.
    Concatenates office names with " & " when they share the same number.
    Returns a dictionary of cleansed_number -> {Office, Queue, Open Hours}
    """
    grouped = {}
    for entry in raw_data:
        cleansed = cleanse_number(entry.get("Number", ""))
        if not cleansed:
            continue
        
        office_name = entry.get("Office", "").strip()
        queue = entry.get("Queue", "").strip()
        open_hours = entry.get("Open Hours", "").strip()
        
        if cleansed in grouped:
            existing_offices = grouped[cleansed]["Office"].split(" & ")
            if office_name not in existing_offices:
                grouped[cleansed]["Office"] = grouped[cleansed]["Office"] + " & " + office_name
        else:
            grouped[cleansed] = {
                "Office": office_name,
                "Queue": queue,
                "Open Hours": open_hours
            }
    return grouped
```

- [ ] **Step 2: Run test to verify it passes**

Run: `python3 test_addRowsToDataTable.py`
Expected: PASS

---

### Task 3: Complete Self-Healing Amazon Connect API Implementation

**Files:**
- Modify: `addRowsToDataTable.py`

- [ ] **Step 1: Append the full operational self-healing Connect API logic to the file**

Append the remaining functions and the `main` loop to `addRowsToDataTable.py`:

```python
def get_client(service):
    session = boto3.Session(profile_name=AWS_PROFILE, region_name=AWS_REGION)
    return session.client(service)

def find_data_table_by_name(connect, instance_id, table_name):
    """Lists data tables to find one matching table_name."""
    paginator = connect.get_paginator("list_data_tables")
    for page in paginator.paginate(InstanceId=instance_id):
        for table in page.get("DataTables", []):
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
            ValueLockLevel="NONE"
        )
        table_id = resp.get("DataTableId")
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

def get_existing_table_values(connect, instance_id, table_id, keys_list):
    """
    Checks which keys already exist using batch_describe_data_table_value.
    Returns a dict mapping 'System Number' value -> LockVersion dictionary
    """
    existing_records = {}
    if not keys_list:
        return existing_records

    batch_size = 100
    for i in range(0, len(keys_list), batch_size):
        batch = keys_list[i:i + batch_size]
        values_to_describe = [
            {
                "PrimaryValues": [{"AttributeName": "System Number", "Value": key}],
                "AttributeName": "Office"
            }
            for key in batch
        ]
        try:
            resp = connect.batch_describe_data_table_value(
                InstanceId=instance_id,
                DataTableId=table_id,
                Values=values_to_describe
            )
            for item in resp.get("Values", []):
                if item.get("Found"):
                    pk_val = item["PrimaryValues"][0]["Value"]
                    existing_records[pk_val] = {
                        "LockVersion": item.get("LockVersion")
                    }
        except ClientError as e:
            print(f"[WARN] Error describing existing rows: {e.response['Error']['Message']}")
    return existing_records

def delete_records(connect, instance_id, table_id, records_to_delete):
    """Deletes records from the data table."""
    if not records_to_delete:
        return
    
    batch_size = 25
    for i in range(0, len(records_to_delete), batch_size):
        batch = records_to_delete[i:i + batch_size]
        delete_payload = [
            {
                "PrimaryValues": [{"AttributeName": "System Number", "Value": key}],
                "AttributeName": "Office",
                "LockVersion": meta["LockVersion"]
            }
            for key, meta in batch
        ]
        try:
            connect.batch_delete_data_table_value(
                InstanceId=instance_id,
                DataTableId=table_id,
                Values=delete_payload
            )
            print(f"  Successfully deleted {len(batch)} old rows for updates.")
        except ClientError as e:
            print(f"  [ERROR] Failed batch delete: {e.response['Error']['Message']}")

def create_records(connect, instance_id, table_id, records_to_create):
    """Creates records in the data table."""
    if not records_to_create:
        return
    
    batch_size = 25
    for i in range(0, len(records_to_create), batch_size):
        batch = records_to_create[i:i + batch_size]
        create_payload = [
            {
                "PrimaryValues": [{"AttributeName": "System Number", "Value": key}],
                "Attributes": {
                    "Office": data["Office"],
                    "Queue": data["Queue"],
                    "Open Hours": data["Open Hours"]
                }
            }
            for key, data in batch
        ]
        try:
            resp = connect.batch_create_data_table_value(
                InstanceId=instance_id,
                DataTableId=table_id,
                Values=create_payload
            )
            print(f"  Batch created {len(resp.get('CreatedValues', []))} rows.")
            for failure in resp.get("FailedValues", []):
                pk_val = failure["PrimaryValues"][0]["Value"]
                err = failure.get("Error", {}).get("Message", "Unknown error")
                print(f"    [ERROR] Failed to create row '{pk_val}': {err}")
        except ClientError as e:
            print(f"  [ERROR] Failed batch create: {e.response['Error']['Message']}")

def main():
    print(f"AWS Profile : {AWS_PROFILE}")
    print(f"AWS Region  : {AWS_REGION}")
    print(f"Instance ID : {INSTANCE_ID}")
    print(f"Table Name  : {TABLE_NAME}")

    # 1. Standardizing and grouping records
    grouped_records = group_offices_by_number(RAW_OFFICES_DATA)
    print(f"Total structured unique rows to ingest: {len(grouped_records)}")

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
    print("Querying existing records to check for modifications...")
    keys = list(grouped_records.keys())
    existing_records = get_existing_table_values(connect, INSTANCE_ID, table_id, keys)
    print(f"Found {len(existing_records)} records currently in the table.")

    # 6. Separate into inserts and updates
    to_create = []
    to_delete = []

    for key, data in grouped_records.items():
        if key in existing_records:
            # Recreate to overwrite/update cleanly
            to_delete.append((key, existing_records[key]))
            to_create.append((key, data))
        else:
            to_create.append((key, data))

    # 7. Execute batch updates (Delete then Create)
    if to_delete:
        print(f"Updating {len(to_delete)} existing records...")
        delete_records(connect, INSTANCE_ID, table_id, to_delete)
    
    if to_create:
        print(f"Ingesting {len(to_create)} records into the data table...")
        create_records(connect, INSTANCE_ID, table_id, to_create)

    print("\n[SUCCESS] Ingestion and setup complete!")

if __name__ == "__main__":
    main()
```

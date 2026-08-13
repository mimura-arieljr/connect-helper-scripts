# Design Specification: reception_numbers Data Table Script

## 1. Overview
The goal is to create a Python script that ensures an Amazon Connect Data Table named `reception_numbers` exists and is populated with high-quality, cleansed, and deduplicated office reception data. 

## 2. Table Definition
- **Table Name**: `reception_numbers`
- **Description**: `Reception phone numbers, offices, queues, and open hours`
- **Attributes**:
  - `System Number` (Primary Key, Type: `TEXT` / String of digits with no formatting)
  - `Office` (Type: `TEXT` / String)
  - `Queue` (Type: `TEXT` / String)
  - `Open Hours` (Type: `TEXT` / String)

## 3. Data Cleansing & Deduplication Logic
- **Number Cleansing**: Removes all parentheses, spaces, and other non-digit characters. E.g., `(07) 3809 7400` -> `0738097400`.
- **Deduplication**: Groups office names that share the exact same cleansed `System Number`, concatenating them with `" & "` to form a single combined entry (e.g., `Palm Beach (Gold Coast) & Southport (Gold Coast)`).

## 4. Self-Healing Process Flow
1. **Connect & Authenticate**: Instantiate Amazon Connect client using boto3.
2. **Table Existence Check**:
   - Query `list_data_tables` to find a table named `reception_numbers`.
   - If found, retrieve its `DataTableId`.
   - If not found, call `create_data_table` with name `reception_numbers`.
3. **Attributes Definition**:
   - Call `list_data_table_attributes` for the table.
   - Create any missing attributes (`System Number`, `Office`, `Queue`, `Open Hours`) using `create_data_table_attribute`. `System Number` must be designated as `Primary=True`.
4. **Data Ingestion**:
   - Call `batch_describe_data_table_value` for all candidate rows to check their current status.
   - If a row does not exist, insert it using `batch_create_data_table_value`.
   - If a row exists but its attributes have changed, perform a `batch_delete_data_table_value` followed by `batch_create_data_table_value` to update it cleanly without optimistic lock version complications.

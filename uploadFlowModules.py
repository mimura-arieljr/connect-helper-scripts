# uploadFlowModules.py
# Purpose: Uploads Amazon Connect contact flow modules from local JSON files to a target
#          Connect instance, with ARN substitution support via a mapping file.
#          Skips modules that already exist in the target instance (matched by name).
#
# Usage:
#   python3 uploadFlowModules.py \
#     --input-dir ./wisr_flow_modules \
#     --target-instance-id <target-instance-id> \
#     --target-profile <aws-cli-profile> \
#     --target-region <aws-region> \
#     --mapping-file ./mapping.json
#
# Limitations:
#   - ARNs that are dynamically constructed at runtime inside the flow (e.g. built from
#     contact attributes) will not be substituted — those need to be handled separately.
#   - Skips existing modules by name only — does not check if the content differs.
#   - The mapping file must be fully populated before running. Any unmapped ARNs will
#     remain as source ARNs in the uploaded content, causing broken references at runtime.
#   - Does not handle module dependencies or upload ordering.

import boto3
import json
import os
import argparse


def load_modules_from_dir(input_dir):
    modules = []
    for filename in os.listdir(input_dir):
        if filename.endswith(".json"):
            filepath = os.path.join(input_dir, filename)
            with open(filepath, "r") as f:
                module = json.load(f)
                modules.append((filename, module))
    return modules


def load_mapping(mapping_file):
    with open(mapping_file, "r") as f:
        mapping = json.load(f)

    # Warn about any unmapped ARNs
    empty = [k for k, v in mapping.items() if not v.strip()]
    if empty:
        print(f"  WARNING: {len(empty)} ARN(s) in mapping have no target value and will be skipped:")
        for arn in empty:
            print(f"    {arn}")

    # Only return entries that are fully mapped
    return {k: v for k, v in mapping.items() if v.strip()}


def apply_mapping(content, mapping):
    """Replace all source ARNs in content string with target ARNs."""
    if isinstance(content, dict):
        content = json.dumps(content)
    for source_arn, target_arn in mapping.items():
        content = content.replace(source_arn, target_arn)
    return content


def get_existing_module_names(connect_client, instance_id):
    paginator = connect_client.get_paginator("list_contact_flow_modules")
    existing = set()
    for page in paginator.paginate(InstanceId=instance_id):
        for module in page.get("ContactFlowModulesSummaryList", []):
            existing.add(module["Name"])
    return existing


def upload_flow_module(connect_client, instance_id, module, mapping):
    content = apply_mapping(module.get("Content", ""), mapping)

    kwargs = {
        "InstanceId": instance_id,
        "Name": module["Name"],
        "Content": content,
    }

    description = module.get("Description", "")
    if description:
        kwargs["Description"] = description

    response = connect_client.create_contact_flow_module(**kwargs)
    return response["Id"]


def main():
    parser = argparse.ArgumentParser(description="Upload Connect Flow Modules with ARN substitution.")
    parser.add_argument("--input-dir", required=True, help="Directory containing flow module JSON files")
    parser.add_argument("--target-instance-id", required=True, help="Target Amazon Connect instance ID")
    parser.add_argument("--target-profile", required=True, help="AWS CLI profile for the target account")
    parser.add_argument("--target-region", default=None, help="AWS region of the target instance")
    parser.add_argument("--mapping-file", default="./mapping.json", help="Path to ARN mapping file (default: ./mapping.json)")
    args = parser.parse_args()

    modules = load_modules_from_dir(args.input_dir)
    if not modules:
        print("No JSON files found in the input directory.")
        return

    print(f"Loading ARN mapping from {args.mapping_file}...")
    mapping = load_mapping(args.mapping_file)
    print(f"Loaded {len(mapping)} mapped ARN(s).\n")

    session = boto3.Session(profile_name=args.target_profile, region_name=args.target_region)
    connect_client = session.client("connect")

    print("Fetching existing flow modules in target instance...")
    existing_names = get_existing_module_names(connect_client, args.target_instance_id)
    print(f"Found {len(existing_names)} existing module(s) in target.\n")

    print(f"Uploading {len(modules)} module(s)...\n")
    skipped, succeeded, failed = [], [], []

    for filename, module in modules:
        name = module.get("Name", filename)

        if name in existing_names:
            print(f"  ~ SKIP  {name} (already exists)")
            skipped.append(name)
            continue

        try:
            module_id = upload_flow_module(connect_client, args.target_instance_id, module, mapping)
            print(f"  ✓ OK    {name} → {module_id}")
            succeeded.append(name)
        except Exception as e:
            print(f"  ✗ FAIL  {name}: {e}")
            failed.append((name, str(e)))

    print(f"\nDone. {len(succeeded)} uploaded, {len(skipped)} skipped, {len(failed)} failed.")
    if failed:
        print("\nFailed modules:")
        for name, err in failed:
            print(f"  - {name}: {err}")


if __name__ == "__main__":
    main()

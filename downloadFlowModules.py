# downloadFlowModules.py
# Purpose: Downloads Amazon Connect contact flow modules from a source Connect instance,
#          filtered by a name prefix, and saves them as JSON files locally.
#
# Usage:
#   python3 downloadFlowModules.py \
#     --instance-id <source-instance-id> \
#     --profile <aws-cli-profile> \
#     --region <aws-region> \
#     --output-dir ./wisr_flow_modules
#
# Limitations:
#   - The Content field in flow modules is typically a JSON string (not a dict).
#     The upload script handles both cases.
#   - Flow module Content may contain ARN references to queues, lambdas, views, and
#     other modules that are account-specific. These must be remapped before uploading
#     to a different account using the mapping file approach in uploadFlowModules.py.
#   - Does not download AWS-managed modules.

import boto3
import json
import os
import argparse


def list_flow_modules(connect_client, instance_id, prefix="Wisr_"):
    """List all contact flow modules filtered by prefix."""
    paginator = connect_client.get_paginator("list_contact_flow_modules")
    matched = []

    for page in paginator.paginate(InstanceId=instance_id):
        for module in page.get("ContactFlowModulesSummaryList", []):
            if module["Name"].startswith(prefix):
                matched.append(module)

    return matched


def download_flow_module(connect_client, instance_id, module_id, output_dir):
    """Download a single flow module's full definition and save as JSON."""
    response = connect_client.describe_contact_flow_module(
        InstanceId=instance_id,
        ContactFlowModuleId=module_id
    )
    module = response["ContactFlowModule"]
    filename = f"{module['Name']}.json"
    filepath = os.path.join(output_dir, filename)

    with open(filepath, "w") as f:
        json.dump(module, f, indent=2, default=str)

    return filepath


def main():
    parser = argparse.ArgumentParser(description="Download Amazon Connect Flow Modules with a given prefix.")
    parser.add_argument("--instance-id", required=True, help="Amazon Connect instance ID")
    parser.add_argument("--prefix", default="Wisr_", help="Module name prefix filter (default: Wisr_)")
    parser.add_argument("--output-dir", default="./flow_modules_output", help="Directory to save module JSON files")
    parser.add_argument("--profile", default=None, help="AWS CLI profile name (optional)")
    parser.add_argument("--region", default=None, help="AWS region (optional)")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    session = boto3.Session(profile_name=args.profile, region_name=args.region)
    connect_client = session.client("connect")

    print(f"Fetching flow modules with prefix '{args.prefix}' from instance {args.instance_id}...")
    modules = list_flow_modules(connect_client, args.instance_id, prefix=args.prefix)

    if not modules:
        print("No matching flow modules found.")
        return

    print(f"Found {len(modules)} module(s). Downloading...")
    for module in modules:
        try:
            filepath = download_flow_module(connect_client, args.instance_id, module["Id"], args.output_dir)
            print(f"  ✓ {module['Name']} → {filepath}")
        except Exception as e:
            print(f"  ✗ {module['Name']} (ID: {module['Id']}): {e}")

    print("\nDone.")


if __name__ == "__main__":
    main()

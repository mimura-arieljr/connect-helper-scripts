# downloadViews.py
# Purpose: Downloads Amazon Connect Views from a source Connect instance,
#          filtered by a name prefix, and saves them as JSON files locally.
#
# Usage:
#   python3 downloadViews.py \
#     --instance-id <source-instance-id> \
#     --profile <aws-cli-profile> \
#     --prefix Wisr_ \
#     --region <aws-region> \
#     --output-dir ./wisr_views
#
# Limitations:
#   - Only downloads CUSTOMER_MANAGED views (not AWS_MANAGED).
#   - The response key from the API is ViewsSummaryList, not Views — this is already
#     handled but worth knowing if you extend the script.
#   - Does not handle view versioning — always downloads the latest version.
#   - The Content field in the downloaded JSON may be a nested dict or a JSON string
#     depending on the boto3 version. The upload script handles both cases.

import boto3
import json
import os
import argparse


def list_views(connect_client, instance_id, prefix="Wisr_"):
    """List all views filtered by prefix."""
    paginator = connect_client.get_paginator("list_views")
    matched_views = []

    for page in paginator.paginate(InstanceId=instance_id, Type="CUSTOMER_MANAGED"):
        for view in page.get("ViewsSummaryList", []):
            if view["Name"].startswith(prefix):
                matched_views.append(view)

    return matched_views


def download_view(connect_client, instance_id, view_id, output_dir):
    """Download a single view's full definition and save as JSON."""
    response = connect_client.describe_view(
        InstanceId=instance_id,
        ViewId=view_id
    )
    view = response["View"]
    view_name = view["Name"]
    filename = f"{view_name}.json"
    filepath = os.path.join(output_dir, filename)

    with open(filepath, "w") as f:
        json.dump(view, f, indent=2, default=str)

    return filepath


def main():
    parser = argparse.ArgumentParser(description="Download Amazon Connect Views with a given prefix.")
    parser.add_argument("--instance-id", required=True, help="Amazon Connect instance ID")
    parser.add_argument("--prefix", default="Wisr_", help="View name prefix filter (default: Wisr_)")
    parser.add_argument("--output-dir", default="./views_output", help="Directory to save view JSON files")
    parser.add_argument("--profile", default=None, help="AWS CLI profile name (optional)")
    parser.add_argument("--region", default=None, help="AWS region (optional, falls back to profile/env)")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    session = boto3.Session(profile_name=args.profile, region_name=args.region)
    connect_client = session.client("connect")

    print(f"Fetching views with prefix '{args.prefix}' from instance {args.instance_id}...")
    views = list_views(connect_client, args.instance_id, prefix=args.prefix)

    if not views:
        print("No matching views found.")
        return

    print(f"Found {len(views)} view(s). Downloading...")
    for view in views:
        try:
            filepath = download_view(connect_client, args.instance_id, view["Id"], args.output_dir)
            print(f"  ✓ {view['Name']} → {filepath}")
        except Exception as e:
            print(f"  ✗ {view['Name']} (ID: {view['Id']}): {e}")

    print("\nDone.")


if __name__ == "__main__":
    main()

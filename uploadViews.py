# uploadViews.py
# Purpose: Uploads Amazon Connect Views from local JSON files to a target Connect
#          instance. Skips views that already exist in the target instance (matched by name).
#
# Usage:
#   python3 uploadViews.py \
#     --input-dir ./wisr_views \
#     --target-instance-id <target-instance-id> \
#     --target-profile <aws-cli-profile> \
#     --target-region <aws-region>
#
# Limitations:
#   - Skips existing views by name only — does not check if the content differs.
#   - The InputSchema field returned by describe_view is stripped before upload as it
#     is not accepted by create_view. Only Template and Actions are sent.
#   - Description is omitted if empty, as the API enforces a minimum length of 1.
#   - Does not handle view versioning — always creates a new view at $LATEST.
#   - Views do not contain cross-resource ARN references so no mapping file is needed.

import boto3
import json
import os
import argparse


def load_views_from_dir(input_dir):
    """Load all view JSON files from a directory."""
    views = []
    for filename in os.listdir(input_dir):
        if filename.endswith(".json"):
            filepath = os.path.join(input_dir, filename)
            with open(filepath, "r") as f:
                view = json.load(f)
                views.append((filename, view))
    return views


def get_existing_view_names(connect_client, instance_id):
    """Fetch all existing view names in the target instance."""
    paginator = connect_client.get_paginator("list_views")
    existing = set()
    for page in paginator.paginate(InstanceId=instance_id, Type="CUSTOMER_MANAGED"):
        for view in page.get("ViewsSummaryList", []):
            existing.add(view["Name"])
    return existing


def upload_view(connect_client, instance_id, view):
    """Create a new view in the target instance."""
    content = view.get("Content", {})

    # Ensure content is a dict, not a string
    if isinstance(content, str):
        content = json.loads(content)

    # Strip keys not accepted by create_view
    content = {k: v for k, v in content.items() if k in ("Template", "Actions")}

    kwargs = {
        "InstanceId": instance_id,
        "Name": view["Name"],
        "Content": content,
        "Status": view.get("Status", "PUBLISHED"),
    }

    # Only include Description if it's a non-empty string
    description = view.get("Description", "")
    if description:
        kwargs["Description"] = description

    response = connect_client.create_view(**kwargs)
    return response["View"]["Id"]


def main():
    parser = argparse.ArgumentParser(description="Upload Amazon Connect Views to a target AWS account.")
    parser.add_argument("--input-dir", required=True, help="Directory containing view JSON files")
    parser.add_argument("--target-instance-id", required=True, help="Target Amazon Connect instance ID")
    parser.add_argument("--target-profile", required=True, help="AWS CLI profile for the target account")
    parser.add_argument("--target-region", default=None, help="AWS region of the target instance")
    args = parser.parse_args()

    views = load_views_from_dir(args.input_dir)
    if not views:
        print("No JSON files found in the input directory.")
        return

    session = boto3.Session(profile_name=args.target_profile, region_name=args.target_region)
    connect_client = session.client("connect")

    print("Fetching existing views in target instance...")
    existing_names = get_existing_view_names(connect_client, args.target_instance_id)
    print(f"Found {len(existing_names)} existing view(s) in target.")

    print(f"\nUploading {len(views)} view(s)...\n")
    skipped, succeeded, failed = [], [], []

    for filename, view in views:
        name = view.get("Name", filename)

        if name in existing_names:
            print(f"  ~ SKIP  {name} (already exists)")
            skipped.append(name)
            continue

        try:
            view_id = upload_view(connect_client, args.target_instance_id, view)
            print(f"  ✓ OK    {name} → {view_id}")
            succeeded.append(name)
        except Exception as e:
            print(f"  ✗ FAIL  {name}: {e}")
            failed.append((name, str(e)))

    print(f"\nDone. {len(succeeded)} uploaded, {len(skipped)} skipped, {len(failed)} failed.")
    if failed:
        print("\nFailed views:")
        for name, err in failed:
            print(f"  - {name}: {err}")


if __name__ == "__main__":
    main()

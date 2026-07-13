# fillViewArns.py
# Purpose: After uploading views to a target Connect instance, this script fetches
#          the new view ARNs and automatically fills them into an existing mapping.json,
#          matching source view IDs to target view ARNs by view name.
#
# Usage:
#   python3 fillViewArns.py \
#     --mapping-file ./mapping.json \
#     --views-dir ./wisr_views \
#     --target-instance-id <target-instance-id> \
#     --target-profile <aws-cli-profile> \
#     --target-region <aws-region>
#
# Limitations:
#   - Requires the source view JSON files (from downloadViews.py) to be present, as
#     they are used to resolve source view ID -> view name mappings.
#   - Matches source and target views by name — if a view was renamed in the target,
#     it will not be matched and will remain unfilled.
#   - Only fills view ARN entries in the mapping. Lambda, queue, and other ARN types
#     must be filled in manually or by other means.
#   - The queue ARN entry in the mapping always requires manual input.
#   - Appends :$LATEST to target view ARNs to match the source ARN format.

import boto3
import json
import os
import argparse


def build_source_id_to_name(views_dir):
    """Build a map of source view ID -> view name from downloaded view JSON files."""
    id_to_name = {}
    for filename in os.listdir(views_dir):
        if not filename.endswith(".json"):
            continue
        filepath = os.path.join(views_dir, filename)
        with open(filepath, "r") as f:
            view = json.load(f)
        view_id = view.get("Id", "")
        view_name = view.get("Name", "")
        if view_id and view_name:
            id_to_name[view_id] = view_name
    return id_to_name


def get_target_views(connect_client, instance_id):
    """Fetch all views from the target instance, returning name -> ARN map."""
    paginator = connect_client.get_paginator("list_views")
    name_to_arn = {}
    for page in paginator.paginate(InstanceId=instance_id, Type="CUSTOMER_MANAGED"):
        for view in page.get("ViewsSummaryList", []):
            name_to_arn[view["Name"]] = view["Arn"]
    return name_to_arn


def main():
    parser = argparse.ArgumentParser(description="Fill view ARNs in mapping.json from the target Connect instance.")
    parser.add_argument("--mapping-file", required=True, help="Path to the mapping.json file to update")
    parser.add_argument("--views-dir", required=True, help="Directory containing source view JSON files (for ID->name resolution)")
    parser.add_argument("--target-instance-id", required=True, help="Target Amazon Connect instance ID")
    parser.add_argument("--target-profile", required=True, help="AWS CLI profile for the target account")
    parser.add_argument("--target-region", default=None, help="AWS region of the target instance")
    args = parser.parse_args()

    with open(args.mapping_file, "r") as f:
        mapping = json.load(f)

    print(f"Loading source view ID -> name map from {args.views_dir}...")
    id_to_name = build_source_id_to_name(args.views_dir)
    print(f"  Resolved {len(id_to_name)} source view(s).")

    print(f"\nFetching views from target instance {args.target_instance_id}...")
    session = boto3.Session(profile_name=args.target_profile, region_name=args.target_region)
    connect_client = session.client("connect")
    name_to_arn = get_target_views(connect_client, args.target_instance_id)
    print(f"  Found {len(name_to_arn)} view(s) in target instance.")

    filled, skipped, not_found = [], [], []

    print("\nFilling view ARNs...\n")
    for source_arn in list(mapping.keys()):
        if "/view/" not in source_arn:
            continue
        if mapping[source_arn]:
            continue  # already filled

        # Extract view ID from source ARN (strip :$LATEST suffix if present)
        view_id = source_arn.split("/view/")[-1].split(":")[0]
        view_name = id_to_name.get(view_id)

        if not view_name:
            print(f"  ? UNRESOLVED  {source_arn} (no matching source file found)")
            skipped.append(source_arn)
            continue

        target_arn = name_to_arn.get(view_name)
        if not target_arn:
            print(f"  ✗ NOT FOUND   {view_name} (not in target instance)")
            not_found.append(view_name)
            continue

        # Append :$LATEST to match the source ARN format
        mapping[source_arn] = f"{target_arn}:$LATEST"
        print(f"  ✓ FILLED      {view_name}")
        filled.append(view_name)

    with open(args.mapping_file, "w") as f:
        json.dump(mapping, f, indent=2)

    print(f"\nDone. {len(filled)} filled, {len(skipped)} unresolved, {len(not_found)} not found in target.")
    print(f"Updated mapping written to {args.mapping_file}")

    if not_found:
        print("\nViews not found in target (may not have been uploaded yet):")
        for name in not_found:
            print(f"  - {name}")

    remaining = [k for k, v in mapping.items() if not v]
    if remaining:
        print(f"\nStill unfilled in mapping ({len(remaining)}):")
        for k in remaining:
            print(f"  - {k}")


if __name__ == "__main__":
    main()

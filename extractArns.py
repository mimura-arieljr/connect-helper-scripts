# extractArns.py
# Purpose: Scans downloaded Connect resource JSON files (views or flow modules) and
#          extracts all unique AWS ARNs found in the Content field. Outputs a mapping
#          skeleton JSON file with source ARNs as keys and empty strings as values,
#          ready to be filled in with target ARNs before running an upload script.
#
# Usage:
#   python3 extractArns.py \
#     --input-dir ./wisr_flow_modules \
#     --output-file ./mapping.json
#
# Limitations:
#   - Uses regex to find ARNs in raw content strings. ARNs that are dynamically
#     constructed at runtime inside the flow (e.g. built from contact attributes)
#     will not be detected and must be handled manually.
#   - Does not validate whether extracted ARNs are still active or correct.
#   - If run against an already-populated mapping.json, existing target values will
#     be overwritten with empty strings. Back up your mapping file before re-running.

import json
import os
import re
import argparse


# Matches any AWS ARN
ARN_PATTERN = re.compile(r'arn:aws:[a-zA-Z0-9\-]+:[a-zA-Z0-9\-]*:\d{12}:[^\s"\\,}]+')


def extract_arns_from_dir(input_dir):
    """Scan all JSON files and extract unique ARNs from Content fields."""
    all_arns = set()

    for filename in os.listdir(input_dir):
        if not filename.endswith(".json"):
            continue
        filepath = os.path.join(input_dir, filename)
        with open(filepath, "r") as f:
            module = json.load(f)

        content = module.get("Content", "")
        if isinstance(content, dict):
            content = json.dumps(content)

        found = ARN_PATTERN.findall(content)
        all_arns.update(found)

    return sorted(all_arns)


def group_arns(arns):
    """Group ARNs by service for readability."""
    groups = {}
    for arn in arns:
        parts = arn.split(":")
        service = parts[2] if len(parts) > 2 else "unknown"
        groups.setdefault(service, []).append(arn)
    return groups


def main():
    parser = argparse.ArgumentParser(description="Extract ARNs from Connect resource JSON files and generate a mapping skeleton.")
    parser.add_argument("--input-dir", required=True, help="Directory containing downloaded JSON files")
    parser.add_argument("--output-file", default="./mapping.json", help="Output path for the mapping skeleton (default: ./mapping.json)")
    args = parser.parse_args()

    print(f"Scanning {args.input_dir} for ARNs...")
    arns = extract_arns_from_dir(args.input_dir)

    if not arns:
        print("No ARNs found.")
        return

    groups = group_arns(arns)
    print(f"\nFound {len(arns)} unique ARN(s):\n")
    for service, service_arns in groups.items():
        print(f"  [{service}] — {len(service_arns)} ARN(s)")
        for arn in service_arns:
            print(f"    {arn}")

    mapping = {arn: "" for arn in arns}
    with open(args.output_file, "w") as f:
        json.dump(mapping, f, indent=2)

    print(f"\nMapping skeleton written to {args.output_file}")
    print("Fill in the target ARNs (right-hand values) before running the upload script.")


if __name__ == "__main__":
    main()

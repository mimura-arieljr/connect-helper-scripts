#!/usr/bin/env python3
"""
bulk_upload_connect_prompts.py

Bulk-upload audio files from a local folder into Amazon Connect as Prompts.

Flow per file:
  1. Derive a Prompt Name from the filename (stem, sanitized).
  2. Skip if a prompt with that exact name already exists in the instance.
  3. Upload the file to a staging S3 bucket/prefix.
  4. Call connect:CreatePrompt with an S3Uri pointing at that object.

Usage:
  python bulk_upload_connect_prompts.py \
      --folder ./prompts \
      --instance-id 11111111-2222-3333-4444-555555555555 \
      --bucket my-connect-prompt-staging-bucket \
      --prefix connect-prompts/ \
      --region ap-southeast-1

Add --dry-run first to see what WOULD happen without creating anything.
"""

import argparse
import logging
import re
import sys
import time
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("bulk_upload_connect_prompts")

# Amazon Connect prompt Name rules (per API docs): 1-127 chars.
# Being conservative here and stripping anything that isn't alnum/space/_/-
NAME_SANITIZE_RE = re.compile(r"[^A-Za-z0-9 _\-]")
MAX_NAME_LEN = 127

# Extend if you also stage other formats, but note Connect officially
# supports WAV (8kHz, 8-bit, mono, PCM/u-law/A-law) for prompts.
DEFAULT_EXTENSIONS = {".wav"}


def sanitize_name(stem: str) -> str:
    name = NAME_SANITIZE_RE.sub("_", stem).strip()
    if not name:
        name = "untitled"
    return name[:MAX_NAME_LEN]


def list_existing_prompt_names(connect_client, instance_id: str) -> set[str]:
    """Page through list_prompts and return the set of existing prompt names."""
    names = set()
    paginator = connect_client.get_paginator("list_prompts")
    for page in paginator.paginate(InstanceId=instance_id):
        for p in page.get("PromptSummaryList", []):
            names.add(p["Name"])
    return names


def create_prompt_with_retry(connect_client, instance_id, name, s3_uri, description, max_attempts=5):
    """CreatePrompt with basic exponential backoff for throttling."""
    attempt = 0
    while True:
        attempt += 1
        try:
            return connect_client.create_prompt(
                InstanceId=instance_id,
                Name=name,
                Description=description,
                S3Uri=s3_uri,
            )
        except ClientError as e:
            code = e.response.get("Error", {}).get("Code", "")
            if code in ("ThrottlingException", "TooManyRequestsException") and attempt < max_attempts:
                wait = 2 ** attempt
                log.warning("Throttled creating prompt '%s', retrying in %ss...", name, wait)
                time.sleep(wait)
                continue
            raise


def main():
    parser = argparse.ArgumentParser(description="Bulk-upload local audio files as Amazon Connect prompts")
    parser.add_argument("--folder", required=True, help="Local folder containing audio files")
    parser.add_argument("--instance-id", required=True, help="Amazon Connect instance ID")
    parser.add_argument("--bucket", required=True, help="S3 bucket to stage uploads in")
    parser.add_argument("--prefix", default="connect-prompts/", help="S3 key prefix (default: connect-prompts/)")
    parser.add_argument("--region", default=None, help="AWS region (defaults to your configured/default region)")
    parser.add_argument(
        "--extensions",
        nargs="*",
        default=None,
        help="File extensions to include, e.g. --extensions .wav .mp3 (default: .wav)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Show what would happen, make no changes")
    args = parser.parse_args()

    folder = Path(args.folder)
    if not folder.is_dir():
        log.error("Folder not found: %s", folder)
        sys.exit(1)

    extensions = {e.lower() for e in (args.extensions or DEFAULT_EXTENSIONS)}
    files = sorted(f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in extensions)

    if not files:
        log.warning("No files with extensions %s found in %s", extensions, folder)
        return

    session = boto3.Session(region_name=args.region)
    boto_config = Config(retries={"max_attempts": 5, "mode": "standard"})
    s3 = session.client("s3", config=boto_config)
    connect = session.client("connect", config=boto_config)

    log.info("Fetching existing prompt names from instance %s ...", args.instance_id)
    existing_names = list_existing_prompt_names(connect, args.instance_id)
    log.info("Found %d existing prompts.", len(existing_names))

    created, skipped, failed = [], [], []

    for f in files:
        raw_stem = f.stem
        name = sanitize_name(raw_stem)
        if name != raw_stem:
            log.warning("Filename '%s' sanitized to prompt name '%s'", raw_stem, name)

        if name in existing_names:
            log.info("SKIP  '%s' — prompt already exists", name)
            skipped.append(name)
            continue

        key = f"{args.prefix.rstrip('/')}/{f.name}"
        s3_uri = f"s3://{args.bucket}/{key}"

        if args.dry_run:
            log.info("[DRY-RUN] Would upload %s -> %s and create prompt '%s'", f, s3_uri, name)
            continue

        try:
            log.info("Uploading %s -> %s", f, s3_uri)
            s3.upload_file(str(f), args.bucket, key)

            log.info("Creating prompt '%s'", name)
            create_prompt_with_retry(
                connect, args.instance_id, name, s3_uri,
                description=f"Bulk-uploaded from {f.name}",
            )
            created.append(name)
            existing_names.add(name)  # guard against dupes within the same run

        except ClientError as e:
            log.error("FAILED '%s': %s", name, e)
            failed.append((name, str(e)))

    log.info("=" * 50)
    log.info("Done. Created=%d  Skipped=%d  Failed=%d", len(created), len(skipped), len(failed))
    if failed:
        log.info("Failures:")
        for name, err in failed:
            log.info("  - %s: %s", name, err)


if __name__ == "__main__":
    main()
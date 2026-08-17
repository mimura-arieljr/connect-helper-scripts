"""
createQuickResponses.py
-----------------------
Bulk-creates Amazon Connect Quick Responses (canned responses) via the
Amazon Q in Connect (qconnect) boto3 client.

PREREQUISITES:
    - boto3 installed: pip install boto3
    - AWS credentials configured (profile, env vars, or IAM role)
    - Amazon Q in Connect must be enabled on your Connect instance
    - The IAM principal running this script needs:
        qconnect:ListKnowledgeBases
        qconnect:ListQuickResponses
        qconnect:CreateQuickResponse

NOTES:
    - The script auto-discovers the QUICK_RESPONSES knowledge base from your instance.
      If you have multiple, set KNOWLEDGE_BASE_ID manually in the config block.
    - Duplicate detection is done by name (case-insensitive). Existing responses
      with the same name are skipped, not overwritten.
    - Shortcut keys must be unique across all quick responses in the knowledge base.
      The script will also check for shortcut conflicts before creating.
"""

import os
import sys
import boto3
import re
from botocore.exceptions import (
    ClientError,
    NoCredentialsError,
    ProfileNotFound,
    SSOTokenLoadError,
    TokenRetrievalError,
)

# =============================================================================
# CONFIG — update these values before running
# =============================================================================

AWS_PROFILE     = "default"         # AWS CLI profile to use
AWS_REGION      = "ap-southeast-2"  # Region where your Connect instance lives

# Leave as None to auto-discover the QUICK_RESPONSES knowledge base.
# If auto-discovery finds multiple, the script will list them and exit.
# Set this manually to skip discovery, e.g.: "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
KNOWLEDGE_BASE_ID = None

# Channel the responses apply to: "chat", "email", or both: ["chat", "email"]
DEFAULT_CHANNELS = ["chat"]

# Content type for the response body
CONTENT_TYPE = "text/plain"

# If True, activates responses immediately so agents can see and use them.
# Set to False if you want to review before making them visible.
ACTIVATE_ON_CREATE = True

# =============================================================================
# QUICK RESPONSES DATA
# Format:
#   {
#       "name":        Unique name (agents search by this)           [REQUIRED]
#       "shortcut":    Unique shortcut key (agents search by this)   [REQUIRED]
#       "description": Used as the Type/Category label for agents    [OPTIONAL]
#       "content":     The message body to send                      [REQUIRED]
#   }
#
# Naming convention used: "<Category> - <Type>"
# Shortcut convention:    kebab-case abbreviation, max ~20 chars
# =============================================================================

QUICK_RESPONSES = [
    {
        "name":        "Abuse - Opening Offer",
        "shortcut":    "abuse-open",
        "description": "Category: Abuse | Type: Opening - Offer",
        "content": (
            "Thanks for reaching out, I'm really glad you did.\n\n"
            "To help work out the best person to support you, I'll ask a few general questions. "
            "You don't need to share any details of the abuse at this stage.\n\n"
            "Let me know when you're ready, and we can take it one step at a time."
        ),
    },
    {
        "name":        "Abuse - Claim Details Questions",
        "shortcut":    "abuse-claim",
        "description": "Category: Abuse | Type: Claim Details - Questions",
        "content": (
            "I really appreciate you explaining that.\n\n"
            "The last thing I need to check today is the general nature of the abuse. "
            "This is as much detail as we'll go into for now.\n\n"
            "When you're ready, can you let me know whether the abuse was sexual, physical, "
            "psychological, or a combination?"
        ),
    },
    {
        "name":        "Death Benefit - Opening Offer",
        "shortcut":    "death-open",
        "description": "Category: Death Benefit | Type: Opening - Offer",
        "content": (
            "I'm really sorry for your loss.\n\n"
            "One way we may be able to help is by running a free check to see whether there's "
            "a life insurance or death benefit attached to their super. These benefits can "
            "sometimes be paid to a partner, dependants, or the estate when someone passes away.\n\n"
            "To do this, we'd speak with the super fund on your behalf, so I'll need to ask a "
            "few questions about the person who has passed. Are you okay to continue?"
        ),
    },
    {
        "name":        "Death Benefit - Claim Details Document Request",
        "shortcut":    "death-docs",
        "description": "Category: Death Benefit | Type: Claim Details - Document Request",
        "content": (
            "Thanks for sharing this information with me.\n\n"
            "I'll send you an email shortly listing the documents we'll need to complete the "
            "check, then pass everything on to our investigations team so they can take the "
            "next steps."
        ),
    },

    # -------------------------------------------------------------------------
    # ADD MORE QUICK RESPONSES BELOW — copy and paste the block above as needed
    # -------------------------------------------------------------------------
    # {
    #     "name":        "Category - Type Name",
    #     "shortcut":    "cat-type",
    #     "description": "Category: X | Type: Y",
    #     "content":     "Your message here.",
    # },
]

def get_client(profile: str, region: str):
    """
    Builds a boto3 qconnect client using the given profile. Falls back to
    AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY / AWS_SESSION_TOKEN env vars if
    the profile's SSO token is missing/expired (e.g. "Error loading SSO
    Token: Token for <profile> does not exist") or isn't configured at all.
    """
    try:
        session = boto3.Session(profile_name=profile, region_name=region)
        session.get_credentials().get_frozen_credentials()
    except (ProfileNotFound, SSOTokenLoadError, TokenRetrievalError, NoCredentialsError, AttributeError) as e:
        print(f"[WARN] Could not use AWS profile '{profile}' ({e}); falling back to AWS_* environment variables.")
        if not os.environ.get("AWS_ACCESS_KEY_ID") or not os.environ.get("AWS_SECRET_ACCESS_KEY"):
            print("[ERROR] AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY not set in environment. Cannot authenticate.")
            sys.exit(1)
        session = boto3.Session(
            aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
            aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
            aws_session_token=os.environ.get("AWS_SESSION_TOKEN"),
            region_name=region,
        )
    return session.client("qconnect")


def resolve_knowledge_base_id(client, override_id: str | None) -> str:
    if override_id:
        print(f"[config] Using manually set knowledge base ID: {override_id}")
        return override_id

    print("[discovery] Searching for QUICK_RESPONSES knowledge base...")
    paginator = client.get_paginator("list_knowledge_bases")
    qr_bases = []

    for page in paginator.paginate():
        for kb in page.get("knowledgeBaseSummaries", []):
            if kb.get("knowledgeBaseType") == "QUICK_RESPONSES" and kb.get("status") == "ACTIVE":
                qr_bases.append(kb)

    if not qr_bases:
        raise RuntimeError(
            "No active QUICK_RESPONSES knowledge base found. "
            "Make sure Amazon Q in Connect is enabled on your Connect instance."
        )

    if len(qr_bases) > 1:
        print("\n[!] Multiple QUICK_RESPONSES knowledge bases found:")
        for kb in qr_bases:
            print(f"    ID: {kb['knowledgeBaseId']}  Name: {kb['name']}")
        raise RuntimeError(
            "Set KNOWLEDGE_BASE_ID in the config block to specify which one to use."
        )

    kb_id = qr_bases[0]["knowledgeBaseId"]
    print(f"[discovery] Found knowledge base: {qr_bases[0]['name']} ({kb_id})")
    return kb_id


def fetch_existing_quick_responses(client, kb_id: str) -> tuple[set, set]:
    """
    Returns two sets:
      existing_names    — lowercased names of all existing quick responses
      existing_shortcuts — lowercased shortcut keys of all existing quick responses
    """
    existing_names = set()
    existing_shortcuts = set()

    paginator = client.get_paginator("list_quick_responses")
    for page in paginator.paginate(knowledgeBaseId=kb_id):
        for qr in page.get("quickResponseSummaries", []):
            existing_names.add(qr["name"].lower())
            shortcut = qr.get("shortcutKey", "")
            if shortcut:
                existing_shortcuts.add(shortcut.lower())

    print(f"[existing] Found {len(existing_names)} existing quick response(s).")
    return existing_names, existing_shortcuts


def slugify(text: str) -> str:
    """Basic slug for display purposes."""
    return re.sub(r"[^a-z0-9-]", "-", text.lower()).strip("-")


def create_quick_responses(
    client,
    kb_id: str,
    responses: list[dict],
    channels: list[str],
    content_type: str,
    activate: bool,
):
    existing_names, existing_shortcuts = fetch_existing_quick_responses(client, kb_id)

    created = 0
    skipped = 0
    failed  = 0

    for item in responses:
        name     = item["name"]
        shortcut = item["shortcut"]
        desc     = item.get("description", "")
        content  = item["content"]

        # --- Duplicate checks ---
        if name.lower() in existing_names:
            print(f"[skip]   '{name}' — name already exists, skipping.")
            skipped += 1
            continue

        if shortcut.lower() in existing_shortcuts:
            print(f"[skip]   '{name}' — shortcut '{shortcut}' already in use, skipping.")
            skipped += 1
            continue

        # --- Create ---
        try:
            client.create_quick_response(
                knowledgeBaseId=kb_id,
                name=name,
                shortcutKey=shortcut,
                description=desc,
                content={"content": content},
                contentType=content_type,
                channels=channels,
                isActive=activate,
            )
            print(f"[created] '{name}' (shortcut: {shortcut})")
            existing_names.add(name.lower())
            existing_shortcuts.add(shortcut.lower())
            created += 1

        except ClientError as e:
            code = e.response["Error"]["Code"]
            msg  = e.response["Error"]["Message"]
            print(f"[error]  '{name}' — {code}: {msg}")
            failed += 1

    print(f"\n{'='*60}")
    print(f"Done. Created: {created} | Skipped: {skipped} | Failed: {failed}")
    print(f"{'='*60}")


def main():
    print("createQuickResponses.py — Amazon Connect Quick Responses bulk creator")
    print(f"Profile: {AWS_PROFILE} | Region: {AWS_REGION}\n")

    client = get_client(AWS_PROFILE, AWS_REGION)
    kb_id  = resolve_knowledge_base_id(client, KNOWLEDGE_BASE_ID)

    create_quick_responses(
        client=client,
        kb_id=kb_id,
        responses=QUICK_RESPONSES,
        channels=DEFAULT_CHANNELS,
        content_type=CONTENT_TYPE,
        activate=ACTIVATE_ON_CREATE,
    )


if __name__ == "__main__":
    main()
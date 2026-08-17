import os
import sys
import boto3
from botocore.exceptions import (
    ClientError,
    NoCredentialsError,
    ProfileNotFound,
    SSOTokenLoadError,
    TokenRetrievalError,
)

# ── AWS CONFIG ────────────────────────────────────────────────────────────────
INSTANCE_ID  = "4b98940b-8017-410d-9d2d-450e7d94c286"
AWS_REGION   = "ap-southeast-2"
AWS_PROFILE  = "maurice-blackburn-nonprod"                  
# ─────────────────────────────────────────────────────────────────────────────

# ── QUEUES TO CREATE ──────────────────────────────────────────────────────────
# Required fields:
#   - Name                  : str  — unique queue name
#   - HoursOfOperationName  : str  — matched by name at runtime (looked up to get ID)
#
# Optional fields (omit or set to None to use Connect defaults):
#   - Description           : str
#   - MaxContacts           : int  — max contacts in queue (0 = unlimited), None to skip
#   - OutboundCallerIdName  : str  — caller ID name shown on outbound calls, None or "" to skip
#   - OutboundCallerIdNumberE164 : str  — e.g. "+61299998888"; looked up to get ID, None or."" to skip
#   - OutboundFlowName      : str  — outbound whisper flow name; looked up to get ID, None to skip
#   - Tags                  : dict — e.g. {"env": "prod", "team": "cx"}
#
# NOTE: OutboundCallerConfig is only sent if at least one of its sub-fields is set.
# ─────────────────────────────────────────────────────────────────────────────
QUEUES = [
  {
    "Name": "OB_CST_FCC",
    "HoursOfOperationName": "OB_CSTCallBack",
    "Description": "OB_CST_FCC",
    "MaxContacts": None,
    "OutboundCallerIdName": "CST",
    "OutboundCallerIdNumberE164": "+61283481105",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "OB_CST_GIT",
    "HoursOfOperationName": "OB_CSTCallBack",
    "Description": "OB_CST_GIT",
    "MaxContacts": None,
    "OutboundCallerIdName": "CST",
    "OutboundCallerIdNumberE164": "+61283481105",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "OB_CST_SUPER",
    "HoursOfOperationName": "OB_CSTCallBack",
    "Description": "OB_CST_SUPER",
    "MaxContacts": None,
    "OutboundCallerIdName": "CST",
    "OutboundCallerIdNumberE164": "+61283481105",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "OB_CST_PARTNERSHIPS",
    "HoursOfOperationName": "OB_CSTCallBack",
    "Description": "OB_CST_PARTNERSHIPS",
    "MaxContacts": None,
    "OutboundCallerIdName": "CST",
    "OutboundCallerIdNumberE164": "+61283481105",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "OB_CST_MEDNEG",
    "HoursOfOperationName": "OB_CSTCallBack",
    "Description": "OB_CST_MEDNEG",
    "MaxContacts": None,
    "OutboundCallerIdName": "CST",
    "OutboundCallerIdNumberE164": "+61283481105",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "OB_CST_ABUSE",
    "HoursOfOperationName": "OB_CSTCallBack",
    "Description": "OB_CST_ABUSE",
    "MaxContacts": None,
    "OutboundCallerIdName": "CST",
    "OutboundCallerIdNumberE164": "+61283481105",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "OB_CST_UNION",
    "HoursOfOperationName": "OB_CSTCallBack",
    "Description": "OB_CST_UNION",
    "MaxContacts": None,
    "OutboundCallerIdName": "CST",
    "OutboundCallerIdNumberE164": "+61283481105",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "OB_CST_GENERAL",
    "HoursOfOperationName": "OB_CSTCallBack",
    "Description": "OB_CST_GENERAL",
    "MaxContacts": None,
    "OutboundCallerIdName": "CST",
    "OutboundCallerIdNumberE164": "+61283481105",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "IB_CST_SPECIALIST",
    "HoursOfOperationName": "OB_CSTCallBack",
    "Description": "IB_CST_SPECIALIST",
    "MaxContacts": None,
    "OutboundCallerIdName": "CST",
    "OutboundCallerIdNumberE164": "+61283481105",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "OB_CST_DEFAULT",
    "HoursOfOperationName": "OB_CSTCallBack",
    "Description": "OB_CST_DEFAULT",
    "MaxContacts": None,
    "OutboundCallerIdName": "CST",
    "OutboundCallerIdNumberE164": "+61283481105",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "OB_REC_DEFAULT",
    "HoursOfOperationName": "OB_RECCallBack",
    "Description": "OB_REC_DEFAULT",
    "MaxContacts": None,
    "OutboundCallerIdName": "REC",
    "OutboundCallerIdNumberE164": "+61283481105",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  }
]
# ─────────────────────────────────────────────────────────────────────────────


def get_client(service):
    """
    Builds a boto3 client using AWS_PROFILE. Falls back to AWS_ACCESS_KEY_ID /
    AWS_SECRET_ACCESS_KEY / AWS_SESSION_TOKEN env vars if the profile's SSO
    token is missing/expired (e.g. "Error loading SSO Token: Token for
    <profile> does not exist") or the profile isn't configured at all.
    """
    try:
        session = boto3.Session(profile_name=AWS_PROFILE, region_name=AWS_REGION)
        session.get_credentials().get_frozen_credentials()
    except (ProfileNotFound, SSOTokenLoadError, TokenRetrievalError, NoCredentialsError, AttributeError) as e:
        print(f"[WARN] Could not use AWS profile '{AWS_PROFILE}' ({e}); falling back to AWS_* environment variables.")
        if not os.environ.get("AWS_ACCESS_KEY_ID") or not os.environ.get("AWS_SECRET_ACCESS_KEY"):
            print("[ERROR] AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY not set in environment. Cannot authenticate.")
            sys.exit(1)
        session = boto3.Session(
            aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
            aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
            aws_session_token=os.environ.get("AWS_SESSION_TOKEN"),
            region_name=AWS_REGION,
        )
    return session.client(service)


# ── Lookup helpers ────────────────────────────────────────────────────────────

def get_existing_queue_names(connect, instance_id):
    """Return a set of already-existing queue names."""
    names = set()
    paginator = connect.get_paginator("list_queues")
    for page in paginator.paginate(InstanceId=instance_id, QueueTypes=["STANDARD"]):
        for q in page.get("QueueSummaryList", []):
            names.add(q["Name"])
    return names


def get_hours_of_operation_id(connect, instance_id, name):
    """Look up HoursOfOperationId by name. Returns None if not found."""
    paginator = connect.get_paginator("list_hours_of_operations")
    for page in paginator.paginate(InstanceId=instance_id):
        for h in page.get("HoursOfOperationSummaryList", []):
            if h["Name"] == name:
                return h["Id"]
    return None


def get_phone_number_id(connect, instance_id, e164_number):
    """Look up a claimed phone number ID by its E.164 number string."""
    paginator = connect.get_paginator("list_phone_numbers_v2")
    for page in paginator.paginate(InstanceId=instance_id):
        for p in page.get("ListPhoneNumbersSummaryList", []):
            if p.get("PhoneNumber") == e164_number:
                return p["PhoneNumberId"]
    return None


def get_contact_flow_id(connect, instance_id, flow_name):
    """Look up a contact flow ID by name (type OUTBOUND_WHISPER or CONTACT_FLOW)."""
    paginator = connect.get_paginator("list_contact_flows")
    for page in paginator.paginate(InstanceId=instance_id):
        for f in page.get("ContactFlowSummaryList", []):
            if f["Name"] == flow_name:
                return f["Id"]
    return None


# ── Queue creation ────────────────────────────────────────────────────────────

def build_outbound_caller_config(connect, instance_id, queue_def):
    """
    Build OutboundCallerConfig dict only if at least one sub-field is provided.
    Returns None if nothing is configured (so we skip the param entirely).
    """
    caller_id_name   = queue_def.get("OutboundCallerIdName")
    e164_number      = queue_def.get("OutboundCallerIdNumberE164")
    flow_name        = queue_def.get("OutboundFlowName")

    if not any([caller_id_name, e164_number, flow_name]):
        return None

    config = {}

    if caller_id_name:
        config["OutboundCallerIdName"] = caller_id_name

    if e164_number:
        number_id = get_phone_number_id(connect, instance_id, e164_number)
        if number_id is None:
            raise ValueError(
                f"Phone number '{e164_number}' not found in instance. "
                "Make sure it is claimed and assigned to this instance."
            )
        config["OutboundCallerIdNumberId"] = number_id

    if flow_name:
        flow_id = get_contact_flow_id(connect, instance_id, flow_name)
        if flow_id is None:
            raise ValueError(
                f"Outbound flow '{flow_name}' not found in instance."
            )
        config["OutboundFlowId"] = flow_id

    return config


def create_queue(connect, instance_id, queue_def, existing_names):
    name = queue_def["Name"]
    hours_name = queue_def["HoursOfOperationName"]

    # ── Duplicate check ───────────────────────────────────────────────────────
    if name in existing_names:
        print(f"  [SKIP]  '{name}' already exists — skipping.")
        return False

    # ── HoursOfOperation lookup (required) ────────────────────────────────────
    hours_id = get_hours_of_operation_id(connect, instance_id, hours_name)
    if hours_id is None:
        print(f"  [ERROR] '{name}' — HoursOfOperation '{hours_name}' not found. Skipping.")
        return False

    # ── Build API params ──────────────────────────────────────────────────────
    params = {
        "InstanceId":          instance_id,
        "Name":                name,
        "HoursOfOperationId":  hours_id,
    }

    if queue_def.get("Description"):
        params["Description"] = queue_def["Description"]

    if queue_def.get("MaxContacts") is not None:
        params["MaxContacts"] = queue_def["MaxContacts"]

    if queue_def.get("Tags"):
        params["Tags"] = queue_def["Tags"]

    try:
        outbound_config = build_outbound_caller_config(connect, instance_id, queue_def)
        if outbound_config:
            params["OutboundCallerConfig"] = outbound_config
    except ValueError as e:
        print(f"  [ERROR] '{name}' — {e} Skipping.")
        return False

    # ── Create ────────────────────────────────────────────────────────────────
    try:
        resp = connect.create_queue(**params)
        arn  = resp.get("QueueArn", "N/A")
        print(f"  [OK]    '{name}' created — {arn}")
        return True
    except ClientError as e:
        print(f"  [ERROR] '{name}' — {e.response['Error']['Message']}")
        return False


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    connect = get_client("connect")

    print(f"\nTarget instance : {INSTANCE_ID}")
    print(f"Queues to create: {len(QUEUES)}\n")
    print("Fetching existing queues...")
    existing_names = get_existing_queue_names(connect, INSTANCE_ID)
    print(f"Found {len(existing_names)} existing queue(s).\n")
    print("─" * 70)

    created = skipped = errors = 0

    for q in QUEUES:
        name = q.get("Name", "<unnamed>")
        if not name or not q.get("HoursOfOperationName"):
            print(f"  [ERROR] Entry missing required 'Name' or 'HoursOfOperationName'. Skipping.")
            errors += 1
            continue

        result = create_queue(connect, INSTANCE_ID, q, existing_names)
        if result is True:
            created += 1
        elif name in existing_names:
            skipped += 1
        else:
            errors += 1

    print("─" * 70)
    print(f"\nDone.  Created: {created}  |  Skipped: {skipped}  |  Errors: {errors}\n")


if __name__ == "__main__":
    main()
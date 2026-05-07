import boto3
from botocore.exceptions import ClientError

# ── AWS CONFIG ────────────────────────────────────────────────────────────────
INSTANCE_ID  = "e18cd0b2-18df-4772-a4fd-810e37f324a4"
AWS_REGION   = "ap-southeast-2"
AWS_PROFILE  = "covetrus-prod"                  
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
    "Name": "Care Plans e-Commerce",
    "HoursOfOperationName": "Default Hours",
    "Description": "Care Plans e-Commerce",
    "MaxContacts": None,
    "OutboundCallerIdName": "Care Plans e-Commerce",
    "OutboundCallerIdNumberE164": "+61291026071",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "Townsville CS",
    "HoursOfOperationName": "Default Hours",
    "Description": "Townsville CS",
    "MaxContacts": None,
    "OutboundCallerIdName": "Townsville CS",
    "OutboundCallerIdNumberE164": "+61291026074",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "GAS",
    "HoursOfOperationName": "Default Hours",
    "Description": "GAS",
    "MaxContacts": None,
    "OutboundCallerIdName": "GAS",
    "OutboundCallerIdNumberE164": "+61291026075",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "TVL Animal House",
    "HoursOfOperationName": "Default Hours",
    "Description": "TVL Animal House",
    "MaxContacts": None,
    "OutboundCallerIdName": "TVL Animal House",
    "OutboundCallerIdNumberE164": "+61291026076",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "Darwin CS",
    "HoursOfOperationName": "Default Hours",
    "Description": "Darwin CS",
    "MaxContacts": None,
    "OutboundCallerIdName": "Darwin CS",
    "OutboundCallerIdNumberE164": "+61291026078",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "Animal House NSW",
    "HoursOfOperationName": "Default Hours",
    "Description": "Animal House NSW",
    "MaxContacts": None,
    "OutboundCallerIdName": "Animal House NSW",
    "OutboundCallerIdNumberE164": "+61291026082",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "Adelaide CS",
    "HoursOfOperationName": "Default Hours",
    "Description": "Adelaide CS",
    "MaxContacts": None,
    "OutboundCallerIdName": "Adelaide CS",
    "OutboundCallerIdNumberE164": "+61291026084",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "Perth CS",
    "HoursOfOperationName": "Default Hours",
    "Description": "Perth CS",
    "MaxContacts": None,
    "OutboundCallerIdName": "Perth CS",
    "OutboundCallerIdNumberE164": "+61283483591",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "Hobart CS",
    "HoursOfOperationName": "Default Hours",
    "Description": "Hobart CS",
    "MaxContacts": None,
    "OutboundCallerIdName": "Hobart CS",
    "OutboundCallerIdNumberE164": "+61283483593",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "Brisbane CS",
    "HoursOfOperationName": "Default Hours",
    "Description": "Brisbane CS",
    "MaxContacts": None,
    "OutboundCallerIdName": "Brisbane CS",
    "OutboundCallerIdNumberE164": "+61283483594",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "Melbourne CS",
    "HoursOfOperationName": "Default Hours",
    "Description": "Melbourne CS",
    "MaxContacts": None,
    "OutboundCallerIdName": "Melbourne CS",
    "OutboundCallerIdNumberE164": "+61283483595",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "Brisbane AIRC",
    "HoursOfOperationName": "Default Hours",
    "Description": "Brisbane AIRC",
    "MaxContacts": None,
    "OutboundCallerIdName": "Brisbane AIRC",
    "OutboundCallerIdNumberE164": "+61283483596",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "Brisbane Accounts Receivable",
    "HoursOfOperationName": "Default Hours",
    "Description": "Brisbane Accounts Receivable",
    "MaxContacts": None,
    "OutboundCallerIdName": "Brisbane Accounts Receivable",
    "OutboundCallerIdNumberE164": "+61283483597",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "WA No Overflow",
    "HoursOfOperationName": "Default Hours",
    "Description": "WA No Overflow",
    "MaxContacts": None,
    "OutboundCallerIdName": "WA No Overflow",
    "OutboundCallerIdNumberE164": "+61283483598",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "Provet Vi CS",
    "HoursOfOperationName": "Default Hours",
    "Description": "Provet Vi CS",
    "MaxContacts": None,
    "OutboundCallerIdName": "Provet Vi CS",
    "OutboundCallerIdNumberE164": "+61283484101",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "VIC NS VH CS",
    "HoursOfOperationName": "Default Hours",
    "Description": "VIC NS VH CS",
    "MaxContacts": None,
    "OutboundCallerIdName": "VIC NS VH CS",
    "OutboundCallerIdNumberE164": "+61283484105",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "Auckland CS",
    "HoursOfOperationName": "Default Hours",
    "Description": "Auckland CS",
    "MaxContacts": None,
    "OutboundCallerIdName": "Auckland CS",
    "OutboundCallerIdNumberE164": "+61283484126",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "Christchurch CS",
    "HoursOfOperationName": "Default Hours",
    "Description": "Christchurch CS",
    "MaxContacts": None,
    "OutboundCallerIdName": "Christchurch CS",
    "OutboundCallerIdNumberE164": "+61283484182",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "Palmerston North CS",
    "HoursOfOperationName": "Default Hours",
    "Description": "Palmerston North CS",
    "MaxContacts": None,
    "OutboundCallerIdName": "Palmerston North CS",
    "OutboundCallerIdNumberE164": "+61283484216",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "VisionVPM BNE AA",
    "HoursOfOperationName": "Default Hours",
    "Description": "VisionVPM BNE AA",
    "MaxContacts": None,
    "OutboundCallerIdName": "VisionVPM BNE AA",
    "OutboundCallerIdNumberE164": "+61283484223",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "NZ Accounts",
    "HoursOfOperationName": "Default Hours",
    "Description": "NZ Accounts",
    "MaxContacts": None,
    "OutboundCallerIdName": "NZ Accounts",
    "OutboundCallerIdNumberE164": "+61283484257",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "VisionVPM SA AA",
    "HoursOfOperationName": "Default Hours",
    "Description": "VisionVPM SA AA",
    "MaxContacts": None,
    "OutboundCallerIdName": "VisionVPM SA AA",
    "OutboundCallerIdNumberE164": "+61283484292",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "VisionVPM AU AA",
    "HoursOfOperationName": "Default Hours",
    "Description": "VisionVPM AU AA",
    "MaxContacts": None,
    "OutboundCallerIdName": "VisionVPM AU AA",
    "OutboundCallerIdNumberE164": "+61283484294",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "VisionVPM Support",
    "HoursOfOperationName": "Default Hours",
    "Description": "VisionVPM Support",
    "MaxContacts": None,
    "OutboundCallerIdName": "VisionVPM Support",
    "OutboundCallerIdNumberE164": "+61283484311",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "VisionVPM A/Hrs",
    "HoursOfOperationName": "Default Hours",
    "Description": "VisionVPM A/Hrs",
    "MaxContacts": None,
    "OutboundCallerIdName": "VisionVPM A/Hrs",
    "OutboundCallerIdNumberE164": "+61283484318",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "VisionVPM WA AA",
    "HoursOfOperationName": "Default Hours",
    "Description": "VisionVPM WA AA",
    "MaxContacts": None,
    "OutboundCallerIdName": "VisionVPM WA AA",
    "OutboundCallerIdNumberE164": "+61283484363",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "RxWorks CS",
    "HoursOfOperationName": "Default Hours",
    "Description": "RxWorks CS",
    "MaxContacts": None,
    "OutboundCallerIdName": "RxWorks CS",
    "OutboundCallerIdNumberE164": "+61283484373",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "Vision VPM Overflow",
    "HoursOfOperationName": "Default Hours",
    "Description": "Vision VPM Overflow",
    "MaxContacts": None,
    "OutboundCallerIdName": "Vision VPM Overflow",
    "OutboundCallerIdNumberE164": "+61283484395",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "VisionVPM NZ AA",
    "HoursOfOperationName": "Default Hours",
    "Description": "VisionVPM NZ AA",
    "MaxContacts": None,
    "OutboundCallerIdName": "VisionVPM NZ AA",
    "OutboundCallerIdNumberE164": "+61283484397",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "RX Overflow",
    "HoursOfOperationName": "Default Hours",
    "Description": "RX Overflow",
    "MaxContacts": None,
    "OutboundCallerIdName": "RX Overflow",
    "OutboundCallerIdNumberE164": "+61283484413",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "Provet IT",
    "HoursOfOperationName": "Default Hours",
    "Description": "Provet IT",
    "MaxContacts": None,
    "OutboundCallerIdName": "Provet IT",
    "OutboundCallerIdNumberE164": "+61283487321",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  },
  {
    "Name": "NSW CS",
    "HoursOfOperationName": "Default Hours",
    "Description": "NSW CS",
    "MaxContacts": None,
    "OutboundCallerIdName": "NSW CS",
    "OutboundCallerIdNumberE164": "+61291021799",
    "OutboundFlowName": "Default outbound",
    "Tags": {}
  }
    # {
    #     "Name": "Sales_Queue",
    #     "HoursOfOperationName": "Business Hours",
    #     "Description": None,
    #     "MaxContacts": None,
    #     "OutboundCallerIdName": None,
    #     "OutboundCallerIdNumberE164": None,
    #     "OutboundFlowName": "Default outbound",
    #     "Tags": {},
    # },
]
# ─────────────────────────────────────────────────────────────────────────────


def get_client(service):
    session = boto3.Session(profile_name=AWS_PROFILE, region_name=AWS_REGION)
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
# ==============================================================================
# Amazon Connect Hours of Operation Bulk Creation Script
# ------------------------------------------------------------------------------
# Derives one Hours of Operation profile per office from the raw office data,
# parsing the open/close times and state timezone out of the "Open Hours" string.
# Every profile is open Monday-Friday only, with no overrides.
#
# Self-healing: creates missing profiles, and updates existing ones (matched by
# name) when their timezone or weekday config has drifted from the local data.
#
# Credentials come from AWS_PROFILE by default. If that profile's SSO token is
# missing/expired, this falls back to the standard AWS environment variables:
#   export AWS_ACCESS_KEY_ID=...
#   export AWS_SECRET_ACCESS_KEY=...
#   export AWS_SESSION_TOKEN=...
# ==============================================================================

import os
import re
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

# ── RUN CONFIG ────────────────────────────────────────────────────────────────
NAME_SUFFIX = "_OperatingHours"
BUSINESS_DAYS = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY"]
DRY_RUN = False          # True = print the planned changes without calling AWS writes
# ─────────────────────────────────────────────────────────────────────────────

# ── TIMEZONE MAPPING ──────────────────────────────────────────────────────────
# The "Open Hours" strings carry a state abbreviation; these are the IANA zone
# names Amazon Connect expects. Canonical equivalents, if the aliases are ever
# rejected: Queensland=Australia/Brisbane, North=Australia/Darwin,
# South=Australia/Adelaide, Victoria=Australia/Melbourne.
TIMEZONE_MAP = {
    "QLD": "Australia/Queensland",
    "NT":  "Australia/North",
    "SA":  "Australia/South",
    "VIC": "Australia/Victoria",
    "WA":  "Australia/Perth",
}
# ─────────────────────────────────────────────────────────────────────────────

# ── RAW OFFICE DATA ──────────────────────────────────────────────────────────
RAW_OFFICES_DATA = [
    {"Office": "Browns Plains", "Number": "(07) 3809 7400", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Cairns", "Number": "(07) 4051 3233", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Darwin", "Number": "(08) 8914 2300", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (NT Time)"},
    {"Office": "Mackay", "Number": "(07) 4960 7400", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Maroochydore", "Number": "(07) 5430 8700", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Adelaide", "Number": "(08) 7109 2700", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (SA Time)"},
    {"Office": "Bendigo", "Number": "(03) 5444 4969", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Craigieburn", "Number": "(03) 8314 1200", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Dandenong", "Number": "(03) 9794 0403", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Frankston", "Number": "(03) 9784 6100", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Geelong", "Number": "(03) 5221 1152", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Hamilton Hill", "Number": "(08) 9331 1120", "Queue": "VIC_Reception", "Open Hours": "9:00am - 5:00pm (WA Time)"},
    {"Office": "Melbourne", "Number": "(03) 9605 2700", "Queue": "VIC_Reception", "Open Hours": "8:30am-5:30pm (VIC Time)"},
    {"Office": "Mildura", "Number": "(03) 5018 4000", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Perth", "Number": "(08) 6220 4300", "Queue": "VIC_Reception", "Open Hours": "9:00am - 5:00pm (WA Time)"},
    {"Office": "Reservoir", "Number": "(03) 9462 2608", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Ringwood", "Number": "(03) 9876 8555", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Sunshine", "Number": "(03) 9310 2966", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Traralgon", "Number": "(03) 5174 8633", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Wangaratta", "Number": "(03) 5720 1500", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Greensborough", "Number": "(03) 9431 7500", "Queue": "VIC_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Brisbane", "Number": "(07) 3016 0300", "Queue": "QLD_Reception", "Open Hours": "8:00am-5:30pm (QLD Time)"},
    {"Office": "Bundaberg", "Number": "(07) 4111 1900", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Chermside (Brisbane North) (North Lakes)", "Number": "(07) 3490 4700", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Gympie", "Number": "(07) 5430 8700", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Ipswich", "Number": "(07) 3280 7100", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "North Lakes (Brisbane North)", "Number": "(07) 5316 0900", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Palm Beach (Gold Coast)", "Number": "(07) 5561 1300", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Southport (Gold Coast)", "Number": "(07) 5561 1300", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Toowoomba", "Number": "(07) 4646 1000", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Rockhampton", "Number": "(07) 4999 3800", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"},
    {"Office": "Sydney", "Number": "(02) 9261 1488", "Queue": "SYD_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Parramatta", "Number": "(02) 6120 5013", "Queue": "SYD_Reception", "Open Hours": "9:00am-5:00pm (VIC Time)"},
    {"Office": "Townsville", "Number": "(07) 4772 9600", "Queue": "QLD_Reception", "Open Hours": "9:00am-5:00pm (QLD Time)"}
]
# ─────────────────────────────────────────────────────────────────────────────

# Matches "9:00am-5:00pm", "9:00am - 5:00pm", "8:30am-5:30pm", "9am-5pm".
HOURS_PATTERN = re.compile(
    r"(?P<sh>\d{1,2})(?::(?P<sm>\d{2}))?\s*(?P<sap>am|pm)"
    r"\s*[-–—to]+\s*"
    r"(?P<eh>\d{1,2})(?::(?P<em>\d{2}))?\s*(?P<eap>am|pm)",
    re.IGNORECASE,
)

# Matches the trailing "(QLD Time)" / "(WA Time)" state marker.
TIMEZONE_PATTERN = re.compile(r"\(\s*([A-Za-z]+)\s+Time\s*\)", re.IGNORECASE)


def to_24_hour(hour, minute, am_pm):
    """Converts a 12-hour clock reading into (hours, minutes) on a 24-hour clock."""
    hour = int(hour)
    minute = int(minute or 0)
    am_pm = am_pm.lower()
    if am_pm == "am" and hour == 12:
        hour = 0
    elif am_pm == "pm" and hour != 12:
        hour += 12
    return hour, minute


def build_hoo_name(office_name):
    """
    Turns an office name into a Connect-safe Hours of Operation name.
    Non-alphanumeric runs collapse to a single underscore, so
    'Palm Beach (Gold Coast)' -> 'Palm_Beach_Gold_Coast_OperatingHours'.
    """
    slug = re.sub(r"[^A-Za-z0-9]+", "_", (office_name or "").strip()).strip("_")
    return f"{slug}{NAME_SUFFIX}"


def parse_office(entry):
    """
    Parses one raw office record into the shape Connect needs.
    Returns a dict, or None if the record could not be parsed.
    """
    office_name = (entry.get("Office") or "").strip()
    open_hours = (entry.get("Open Hours") or "").strip()

    if not office_name:
        print("  [SKIP] Record with no office name.")
        return None

    hours_match = HOURS_PATTERN.search(open_hours)
    if not hours_match:
        print(f"  [SKIP] '{office_name}': could not parse open hours from '{open_hours}'.")
        return None

    tz_match = TIMEZONE_PATTERN.search(open_hours)
    if not tz_match:
        print(f"  [SKIP] '{office_name}': no '(XX Time)' timezone marker in '{open_hours}'.")
        return None

    state = tz_match.group(1).upper()
    time_zone = TIMEZONE_MAP.get(state)
    if not time_zone:
        print(f"  [SKIP] '{office_name}': unknown state abbreviation '{state}'.")
        return None

    start_h, start_m = to_24_hour(hours_match.group("sh"), hours_match.group("sm"), hours_match.group("sap"))
    end_h, end_m = to_24_hour(hours_match.group("eh"), hours_match.group("em"), hours_match.group("eap"))

    if (end_h, end_m) <= (start_h, start_m):
        print(f"  [SKIP] '{office_name}': close time is not after open time ('{open_hours}').")
        return None

    config = [
        {
            "Day": day,
            "StartTime": {"Hours": start_h, "Minutes": start_m},
            "EndTime": {"Hours": end_h, "Minutes": end_m},
        }
        for day in BUSINESS_DAYS
    ]

    return {
        "Office": office_name,
        "Name": build_hoo_name(office_name),
        "Description": f"{office_name} business hours (Mon-Fri, {open_hours})"[:250],
        "TimeZone": time_zone,
        "Config": config,
    }


def build_desired_profiles(raw_data):
    """Parses every raw record and de-duplicates by generated Hours of Operation name."""
    desired = {}
    for entry in raw_data:
        if not isinstance(entry, dict):
            continue
        parsed = parse_office(entry)
        if not parsed:
            continue
        existing = desired.get(parsed["Name"])
        if existing:
            if existing["Config"] != parsed["Config"] or existing["TimeZone"] != parsed["TimeZone"]:
                print(f"  [WARN] '{parsed['Name']}' appears twice with different hours. Keeping the first.")
            continue
        desired[parsed["Name"]] = parsed
    return desired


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


def list_existing_hours_of_operation(connect, instance_id):
    """Returns a dict of Hours of Operation name -> Id for the instance."""
    existing = {}
    paginator = connect.get_paginator("list_hours_of_operations")
    for page in paginator.paginate(InstanceId=instance_id):
        for summary in page.get("HoursOfOperationSummaryList", []):
            existing[summary.get("Name")] = summary.get("Id")
    return existing


def normalise_config(config):
    """Normalises a Config list into a comparable, order-independent set of tuples."""
    return {
        (
            item.get("Day"),
            int(item.get("StartTime", {}).get("Hours", 0)),
            int(item.get("StartTime", {}).get("Minutes", 0)),
            int(item.get("EndTime", {}).get("Hours", 0)),
            int(item.get("EndTime", {}).get("Minutes", 0)),
        )
        for item in config or []
    }


def needs_update(connect, instance_id, hoo_id, profile):
    """Describes the live profile and reports whether it differs from the local definition."""
    try:
        resp = connect.describe_hours_of_operation(
            InstanceId=instance_id,
            HoursOfOperationId=hoo_id,
        )
    except ClientError as e:
        print(f"    [WARN] Could not describe '{profile['Name']}': {e.response['Error']['Message']}")
        return False

    live = resp.get("HoursOfOperation", {})
    if live.get("TimeZone") != profile["TimeZone"]:
        return True
    return normalise_config(live.get("Config")) != normalise_config(profile["Config"])


def create_profile(connect, instance_id, profile):
    """Creates a single Hours of Operation profile."""
    try:
        resp = connect.create_hours_of_operation(
            InstanceId=instance_id,
            Name=profile["Name"],
            Description=profile["Description"],
            TimeZone=profile["TimeZone"],
            Config=profile["Config"],
        )
        print(f"    [OK] Created '{profile['Name']}' (ID: {resp.get('HoursOfOperationId')})")
        return True
    except ClientError as e:
        print(f"    [ERROR] Failed to create '{profile['Name']}': {e.response['Error']['Message']}")
        return False


def update_profile(connect, instance_id, hoo_id, profile):
    """Updates an existing Hours of Operation profile to match the local definition."""
    try:
        connect.update_hours_of_operation(
            InstanceId=instance_id,
            HoursOfOperationId=hoo_id,
            Description=profile["Description"],
            TimeZone=profile["TimeZone"],
            Config=profile["Config"],
        )
        print(f"    [OK] Updated '{profile['Name']}' (ID: {hoo_id})")
        return True
    except ClientError as e:
        print(f"    [ERROR] Failed to update '{profile['Name']}': {e.response['Error']['Message']}")
        return False


def describe_profile(profile):
    """One-line human summary of a profile, for the plan output."""
    first = profile["Config"][0]
    return (
        f"{first['StartTime']['Hours']:02d}:{first['StartTime']['Minutes']:02d}-"
        f"{first['EndTime']['Hours']:02d}:{first['EndTime']['Minutes']:02d} "
        f"Mon-Fri, {profile['TimeZone']}"
    )


def main():
    print(f"AWS Profile : {AWS_PROFILE}")
    print(f"AWS Region  : {AWS_REGION}")
    print(f"Instance ID : {INSTANCE_ID}")
    print(f"Dry run     : {DRY_RUN}")

    # 1. Parse the raw data into desired Hours of Operation profiles
    print("\nParsing office data...")
    desired = build_desired_profiles(RAW_OFFICES_DATA)
    print(f"Parsed {len(desired)} unique Hours of Operation profiles from {len(RAW_OFFICES_DATA)} records.")
    if not desired:
        print("[ERROR] Nothing to do — no records parsed successfully.")
        sys.exit(1)

    # 2. Setup AWS client
    connect = get_client("connect")

    # 3. Fetch what already exists on the instance
    print("\nListing existing Hours of Operation on the instance...")
    try:
        existing = list_existing_hours_of_operation(connect, INSTANCE_ID)
    except ClientError as e:
        print(f"[ERROR] Could not list Hours of Operation: {e.response['Error']['Message']}")
        sys.exit(1)
    print(f"Found {len(existing)} existing profiles.")

    # 4. Split into creates, updates, and no-ops
    to_create = []
    to_update = []
    unchanged = []

    print("\nReconciling against the instance...")
    for name, profile in sorted(desired.items()):
        hoo_id = existing.get(name)
        if not hoo_id:
            to_create.append(profile)
        elif needs_update(connect, INSTANCE_ID, hoo_id, profile):
            to_update.append((hoo_id, profile))
        else:
            unchanged.append(profile)

    print(f"  To create : {len(to_create)}")
    print(f"  To update : {len(to_update)}")
    print(f"  Unchanged : {len(unchanged)}")

    for profile in to_create:
        print(f"    [CREATE] {profile['Name']}  ->  {describe_profile(profile)}")
    for _, profile in to_update:
        print(f"    [UPDATE] {profile['Name']}  ->  {describe_profile(profile)}")

    if DRY_RUN:
        print("\n[DRY RUN] No changes were sent to Amazon Connect.")
        return

    # 5. Apply the changes
    created = 0
    updated = 0

    if to_create:
        print(f"\nCreating {len(to_create)} Hours of Operation profiles...")
        for profile in to_create:
            if create_profile(connect, INSTANCE_ID, profile):
                created += 1

    if to_update:
        print(f"\nUpdating {len(to_update)} Hours of Operation profiles...")
        for hoo_id, profile in to_update:
            if update_profile(connect, INSTANCE_ID, hoo_id, profile):
                updated += 1

    failures = (len(to_create) - created) + (len(to_update) - updated)
    print(f"\nCreated: {created}  Updated: {updated}  Unchanged: {len(unchanged)}  Failed: {failures}")
    if failures:
        print("[PARTIAL] Some profiles failed — see the errors above.")
        sys.exit(1)
    print("[SUCCESS] Hours of Operation sync complete!")


if __name__ == "__main__":
    main()

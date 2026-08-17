import os
import sys
import boto3
import json
from botocore.exceptions import (
    NoCredentialsError,
    ProfileNotFound,
    SSOTokenLoadError,
    TokenRetrievalError,
)

# ── CONFIG ────────────────────────────────────────────────────────────────────
INSTANCE_ID   = "d04a4549-bb61-41dc-81b6-dbc765c30fdb"
AWS_PROFILE   = "lmg-prod"
AWS_REGION    = "ap-southeast-2"
QUEUE_TYPES   = ["STANDARD"]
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


def list_all_queues(connect, instance_id):
    """Paginate through all queues for the given Connect instance."""
    queues = []
    paginator = connect.get_paginator("list_queues")
    for page in paginator.paginate(InstanceId=instance_id, QueueTypes=QUEUE_TYPES):
        queues.extend(page.get("QueueSummaryList", []))
    return queues


def build_queue_to_profiles_map(connect, instance_id):
    """
    Build a mapping of QueueId -> list of Routing Profile names.
    We paginate all routing profiles, then for each one fetch its associated queues.
    """
    queue_to_profiles = {}

    rp_paginator = connect.get_paginator("list_routing_profiles")
    routing_profiles = []
    for page in rp_paginator.paginate(InstanceId=instance_id):
        routing_profiles.extend(page.get("RoutingProfileSummaryList", []))

    for rp in routing_profiles:
        rp_id   = rp["Id"]
        rp_name = rp["Name"]
        try:
            rq_paginator = connect.get_paginator("list_routing_profile_queues")
            seen_queue_ids = set()
            for page in rq_paginator.paginate(InstanceId=instance_id, RoutingProfileId=rp_id):
                for rq in page.get("RoutingProfileQueueConfigSummaryList", []):
                    q_id = rq["QueueId"]
                    if q_id not in seen_queue_ids:
                        seen_queue_ids.add(q_id)
                        queue_to_profiles.setdefault(q_id, []).append(rp_name)
        except Exception as e:
            print(f"  [warn] Could not fetch queues for routing profile '{rp_name}': {e}")

    return queue_to_profiles


def main():
    connect = get_client("connect")

    print(f"\nFetching queues for Connect instance: {INSTANCE_ID} for profile: {AWS_PROFILE}\n")
    queues = list_all_queues(connect, INSTANCE_ID)
    allQueues = {}

    if not queues:
        print("No queues found.")
        return

    print("Building routing profile associations (this may take a moment)...")
    queue_to_profiles = build_queue_to_profiles_map(connect, INSTANCE_ID)

    print(f"\n{'─' * 80}")
    print(f"{'QUEUE NAME':<35} {'ARN':<55} ROUTING PROFILE(S)")
    print(f"{'─' * 80}")

    for q in sorted(queues, key=lambda x: x["Name"]):
        name = q["Name"]
        arn  = q["Arn"]
        q_id = q["Id"]
        profiles = queue_to_profiles.get(q_id, [])
        profiles_str = ", ".join(profiles) if profiles else "(none)"

        # Also print in the requested compact format
        for profile in (profiles if profiles else ["(none)"]):
            print(f'"{name}" , "{arn}" , "{profile}"')
            allQueues[name] = {"arn": arn, "routing_profiles": profiles}

    print(f"{'─' * 80}")
    print(f"\nTotal queues: {len(queues)}\n")
    return allQueues


if __name__ == "__main__":
    allQueues = main()
    with open("queues_with_profiles.json", "w") as f:
        json.dump(allQueues, f, indent=4)
    print("Queue data with routing profile associations saved to 'queues_with_profiles.json'")
import os
import sys
import boto3
from botocore.exceptions import (
    NoCredentialsError,
    ProfileNotFound,
    SSOTokenLoadError,
    TokenRetrievalError,
)

# --- CONFIGURATION ---
# INSTANCE_ID = 'e4c0c7ea-1323-43dc-8aec-391d4b0c57c1'
INSTANCE_ID = '9e051220-c92f-45cc-bfaa-410eef581028'
AU_QUEUE_ARN = 'arn:aws:connect:ap-southeast-2:520788352746:instance/9e051220-c92f-45cc-bfaa-410eef581028/contact-flow/29c0c9a4-92c9-44fe-9bb1-6cbe97f2da24'
NZ_QUEUE_ARN = ''
REGION = 'ap-southeast-2'
AWS_PROFILE = 'contacx-dev'

AU_SLACK_EMAIL = '"@Chock (Slack)" <aaaasw2mu6tocwoyytzssaiar4@contacx.slack.com>'
NZ_SLACK_EMAIL = ''


def get_client(service):
    """
    Builds a boto3 client using AWS_PROFILE. Falls back to AWS_ACCESS_KEY_ID /
    AWS_SECRET_ACCESS_KEY / AWS_SESSION_TOKEN env vars if the profile's SSO
    token is missing/expired (e.g. "Error loading SSO Token: Token for
    <profile> does not exist") or the profile isn't configured at all.
    """
    try:
        session = boto3.Session(profile_name=AWS_PROFILE, region_name=REGION)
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
            region_name=REGION,
        )
    return session.client(service)


client = get_client('connect')

# Unified keyword list
KEYWORDS = [
    "you're useless", "what country are you based in", "stressing me out", 
    "stressed", "speak to your manager", "speak to someone in Australia", 
    "idiot", "crap", "asshole", "dickhead", "fuck", "fucked", "fucking", 
    "sue", "suicide", "heart attack", "cunt", "prick"
]

def deploy_rule(region_label, queue_arn, slack_email):
    keyword_string = ", ".join([f'"{k}"' for k in KEYWORDS])

    rule_function = (
        f"ContactLens.RealTime.CustomerTranscript.Keywords.Contains({keyword_string}) "
        f"AND Contact.Queue.Arn == \"{queue_arn}\""
    )

    try:
        response = client.create_rule(
            InstanceId=INSTANCE_ID,
            Name=f"Real-Time Alert: {region_label} Inappropriate Language",
            TriggerEventSource={
                'EventSourceName': 'OnRealTimeCallAnalysisAvailable'
            },
            Function=rule_function,
            Actions=[
                {
                    'ActionType': 'SEND_NOTIFICATION',
                    'SendNotificationAction': {
                        'DeliveryMethod': 'EMAIL',
                        'Recipient': {'Address': slack_email},
                        'Subject': f"🚨 Inappropriate Language Detected: {region_label}",
                        'Content': f"(!! 📞) Inappropriate Language Detected: Contact ID $.ContactId. Please investigate.",
                        'ContentType': 'PLAIN_TEXT'
                    }
                }
            ],
            PublishStatus='PUBLISHED'
        )
        print(f" Successfully deployed {region_label} rule: {response['RuleId']}")
    except Exception as e:
        print(f" Failed to deploy {region_label} rule: {str(e)}")

if __name__ == "__main__":
    deploy_rule("AU", AU_QUEUE_ARN, AU_SLACK_EMAIL)
    # deploy_rule("NZ", NZ_QUEUE_ARN, NZ_SLACK_EMAIL)
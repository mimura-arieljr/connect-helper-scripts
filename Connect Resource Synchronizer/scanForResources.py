import boto3
import config
import json

session = boto3.Session(profile_name=config.SOURCE_PROFILE, region_name=config.SOURCE_REGION)
client = session.client('connect')

# Add new resources here.
# Each resource supports:
# - text_patterns: simple string matches against raw flow Content
# - action_types: match against Actions[].Type from parsed flow JSON
SEARCH_TARGETS = [
    # {
    #     "name": "Lex",
    #     "text_patterns": ["arn:aws:lex", "LexBot", "LexV2Bot"],
    #     "action_types": []
    # },
    # {
    #     "name": "HubSpot",
    #     "text_patterns": ["hubspot"],
    #     "action_types": []
    # },
    {
        "name": "Set recording and analytics behavior",
        "text_patterns": ["UpdateContactRecordingBehavior"],
        "action_types": ["UpdateContactRecordingBehavior"]
    },
]


def flow_matches_target(content, flow_json, target):
    content_lower = content.lower()

    for pattern in target.get("text_patterns", []):
        if pattern.lower() in content_lower:
            return True

    action_types = {action.get("Type") for action in flow_json.get("Actions", []) if isinstance(action, dict)}
    for action_type in target.get("action_types", []):
        if action_type in action_types:
            return True

    return False

def find_resources_in_flows():
    print (f"Scanning Contact Flows in instance {config.SOURCE_INSTANCE_ID} for references.")
    print("Scanning Contact Flows for the listed resources...\n")
    
    paginator = client.get_paginator('list_contact_flows')
    found_by_target = {target["name"]: [] for target in SEARCH_TARGETS}
    
    # Iterate through all flows
    for page in paginator.paginate(InstanceId=config.SOURCE_INSTANCE_ID):
        for flow in page.get('ContactFlowSummaryList', []):
            try:
                # Get the giant JSON string for the flow
                details = client.describe_contact_flow(
                    InstanceId=config.SOURCE_INSTANCE_ID, 
                    ContactFlowId=flow['Id']
                )['ContactFlow']
                
                content = details.get('Content', '')
                try:
                    flow_json = json.loads(content) if content else {}
                except Exception:
                    flow_json = {}
                
                for target in SEARCH_TARGETS:
                    if flow_matches_target(content, flow_json, target):
                        found_by_target[target["name"]].append(flow['Name'])
                        print(f"[FOUND] {target['name']} in: {flow['Name']}")
                    
                # Add more here if you want to search for other keywords or services
                    
            except Exception as e:
                pass 
                
    print("\nScan complete.")
    for target in SEARCH_TARGETS:
        name = target["name"]
        print(f"- {name}: {len(found_by_target[name])} flow(s)")

if __name__ == '__main__':
    find_resources_in_flows()
import boto3
import json
import time
from botocore.exceptions import ClientError
import config

# --- SETUP SESSIONS ---
source_client = boto3.Session(profile_name=config.SOURCE_PROFILE, region_name=config.SOURCE_REGION).client('connect')
target_client = boto3.Session(profile_name=config.TARGET_PROFILE, region_name=config.TARGET_REGION).client('connect')

def get_all_agent_statuses(client, instance_id):
    """Paginate through all Agent Statuses"""
    results = []
    paginator = client.get_paginator('list_agent_statuses')
    for page in paginator.paginate(InstanceId=instance_id):
        results.extend(page['AgentStatusSummaryList'])
    return results

def migrate_agent_statuses():
    print("\n--- Migrating Agent Statuses ---")
    
    # 1. Get Source Statuses
    source_statuses = get_all_agent_statuses(source_client, config.SOURCE_INSTANCE_ID)
    
    # 2. Get Target Statuses to map defaults ("Available", "Offline")
    target_statuses = get_all_agent_statuses(target_client, config.TARGET_INSTANCE_ID)
    target_status_map = {status['Name']: status['Id'] for status in target_statuses}
    
    status_id_map = {}

    for src_status in source_statuses:
        s_name = src_status['Name']
        src_id = src_status['Id']

        # Skip creation if it already exists (e.g., Defaults), but STILL map the ID
        if s_name in target_status_map:
            print(f"[MAPPED] Status '{s_name}' already exists in target.")
            status_id_map[src_id] = target_status_map[s_name]
            continue

        print(f"[CREATE] Migrating Status '{s_name}'...")

        # 3. Get full details to grab the 'State' and 'DisplayOrder'
        details = source_client.describe_agent_status(
            InstanceId=config.SOURCE_INSTANCE_ID, 
            AgentStatusId=src_id
        )['AgentStatus']

        try:
            # 4. Create in Target
            resp = target_client.create_agent_status(
                InstanceId=config.TARGET_INSTANCE_ID,
                Name=s_name,
                Description=details.get('Description', ''),
                State=details['State'],
                DisplayOrder=details.get('DisplayOrder', 1)
            )
            new_id = resp['AgentStatusId']
            status_id_map[src_id] = new_id
            print(f"   -> SUCCESS: Created with ID {new_id}")
            time.sleep(0.5)

        except ClientError as e:
            print(f"   -> ERROR creating status {s_name}: {e}")

    return status_id_map

if __name__ == '__main__':
    status_mapping = migrate_agent_statuses()
    
    with open(config.AGENT_STATUS_MAP_FILE, 'w') as f:
        json.dump(status_mapping, f, indent=4)
        
    print(f"\nDone. Saved map to {config.AGENT_STATUS_MAP_FILE}")
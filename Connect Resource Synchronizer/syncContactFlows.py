import boto3
import json
import time
from botocore.exceptions import ClientError
import config

# --- LOAD PREVIOUS MAPS ---
def load_map(filename):
    try:
        with open(filename, 'r') as f: return json.load(f)
    except FileNotFoundError:
        print(f"[WARN] {filename} not found. Skipping those replacements.")
        return {}

queue_map = load_map(config.QUEUE_MIGRATION_MAP_FILE)
routing_map = load_map(config.ROUTING_PROFILE_MAP_FILE)
prompt_map = load_map(config.PROMPT_MAP_FILE)
hoo_map = load_map(config.HOO_MAP_FILE)
module_map = load_map(config.MODULE_MAP_FILE)

# --- SETUP SESSIONS & CLIENTS ---
source_session = boto3.Session(profile_name=config.SOURCE_PROFILE, region_name=config.SOURCE_REGION)
source_client = source_session.client('connect')

target_session = boto3.Session(profile_name=config.TARGET_PROFILE, region_name=config.TARGET_REGION)
target_client = target_session.client('connect')

def get_all_flows(client, instance_id):
    results = []
    paginator = client.get_paginator('list_contact_flows')
    for page in paginator.paginate(InstanceId=instance_id):
        results.extend(page.get('ContactFlowSummaryList', []))
    return results

def migrate_contact_flows():
    print("\n--- Phase 1: Mapping Existing & Creating Placeholders ---")
    
    source_flows = get_all_flows(source_client, config.SOURCE_INSTANCE_ID)
    target_flows = get_all_flows(target_client, config.TARGET_INSTANCE_ID)
    target_flow_dict = {f['Name']: f for f in target_flows}
    
    flow_id_map = {}
    
    # We track exactly which flows need their JSON updated in Phase 2
    flows_to_update = set() 
    
    for src in source_flows:
        name = src['Name']
        src_id = src['Id']
        flow_type = src['ContactFlowType']
        
        if name in target_flow_dict:
            print(f"[SKIP] Flow '{name}' already exists. Mapping ID but skipping JSON update.")
            flow_id_map[src_id] = target_flow_dict[name]['Id']
        else:
            print(f"[CREATE] Placeholder for '{name}'...")
            try:
                resp = target_client.create_contact_flow(
                    InstanceId=config.TARGET_INSTANCE_ID,
                    Name=name,
                    Type=flow_type,
                    Description=f"Migrated from {config.SOURCE_INSTANCE_ID}",
                    Content='{"Version":"2019-10-30","StartAction":"1234","Actions":[{"Identifier":"1234","Type":"DisconnectParticipant","Parameters":{},"Transitions":{}}]}'
                )
                flow_id_map[src_id] = resp['ContactFlowId']
                
                # Flag this specific flow for Phase 2 processing
                flows_to_update.add(src_id) 
                time.sleep(0.5)
            except ClientError as e:
                print(f"   -> ERROR creating placeholder: {e}")

    print("\n--- Phase 2: Translating JSON and Publishing ---")
    replacements = {
        config.SOURCE_ACCOUNT_ID: config.TARGET_ACCOUNT_ID,
        config.SOURCE_INSTANCE_ID: config.TARGET_INSTANCE_ID,
    }
    
    replacements.update(queue_map)
    replacements.update(routing_map)
    replacements.update(prompt_map)
    replacements.update(hoo_map)
    replacements.update(flow_id_map)
    replacements.update(module_map)

    for src in source_flows:
        name = src['Name']
        src_id = src['Id']
        
        # Stop and skip if this flow was not flagged for an update
        if src_id not in flows_to_update:
            continue
            
        target_id = flow_id_map.get(src_id)
        if not target_id: continue
        
        print(f"[PROCESS] Translating and Publishing '{name}'...")
        
        try:
            details = source_client.describe_contact_flow(InstanceId=config.SOURCE_INSTANCE_ID, ContactFlowId=src_id)['ContactFlow']
            content = details.get('Content')
            
            if not content:
                print(f"   -> [SKIP] No content found for {name}.")
                continue

            for old_str, new_str in replacements.items():
                content = content.replace(old_str, new_str)
                
            target_client.update_contact_flow_content(
                InstanceId=config.TARGET_INSTANCE_ID,
                ContactFlowId=target_id,
                Content=content
            )
            time.sleep(0.5)
            
            print(f"   -> SUCCESS: Saved.")
            time.sleep(0.5)
            
        except ClientError as e:
            error_code = e.response['Error']['Code']
            print(f"   -> [FAILED TO SAVE] {error_code}: {e.response['Error']['Message']}")

    return flow_id_map

if __name__ == '__main__':
    final_flow_map = migrate_contact_flows()
    with open(config.FLOW_MAP_FILE, 'w') as f:
        json.dump(final_flow_map, f, indent=4)
    print(f"\nMigration Complete. Flow map saved to {config.FLOW_MAP_FILE}")
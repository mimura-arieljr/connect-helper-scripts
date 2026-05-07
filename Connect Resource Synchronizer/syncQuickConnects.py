import boto3
import json
import time
from botocore.exceptions import ClientError
import config

# --- SETUP SESSIONS ---
source_session = boto3.Session(profile_name=config.SOURCE_PROFILE, region_name=config.SOURCE_REGION)
source_client = source_session.client('connect')

target_session = boto3.Session(profile_name=config.TARGET_PROFILE, region_name=config.TARGET_REGION)
target_client = target_session.client('connect')

def load_queue_map():
    try:
        with open(config.QUEUE_MIGRATION_MAP_FILE, 'r') as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"CRITICAL: Could not find {config.QUEUE_MIGRATION_MAP_FILE}. Run the queue migration script first!")
        exit(1)

def get_all_quick_connects(client, instance_id):
    """Paginate through all Quick Connects"""
    results = []
    paginator = client.get_paginator('list_quick_connects')
    for page in paginator.paginate(InstanceId=instance_id):
        results.extend(page['QuickConnectSummaryList'])
    print(f"   -> Found {len(results)} Quick Connects.")
    return results

def migrate_quick_connects(queue_map):
    print("\n--- Starting Quick Connect Migration ---")
    
    # 1. Get Source QCs
    source_qcs = get_all_quick_connects(source_client, config.SOURCE_INSTANCE_ID)
    
    # 2. Get Target QCs (to avoid creating duplicates)
    target_qcs = get_all_quick_connects(target_client, config.TARGET_INSTANCE_ID)
    target_qc_names = {qc['Name'] for qc in target_qcs}
    
    for src_qc in source_qcs:
        qc_name = src_qc['Name']
        qc_id = src_qc['Id']
        qc_type = src_qc['QuickConnectType']

        if qc_name in target_qc_names:
            print(f"[SKIP] Quick Connect '{qc_name}' already exists.")
            continue

        # Filter: We skip USER types because we don't have a User Map yet.
        if qc_type == 'USER':
            print(f"[SKIP] Quick Connect '{qc_name}' is type USER. Skipping (requires User migration first).")
            continue
        
        print(f"[PROCESS] Migrating '{qc_name}' (Type: {qc_type})...")

        # 3. Get full details (We need the 'QuickConnectConfig')
        details = source_client.describe_quick_connect(
            InstanceId=config.SOURCE_INSTANCE_ID, 
            QuickConnectId=qc_id
        )['QuickConnect']
        
        src_config = details['QuickConnectConfig']
        new_config = {}

        # 4. Transform the Config based on Type
        try:
            if qc_type == 'QUEUE':
                old_queue_id = src_config['QueueConfig']['QueueId']
                
                # LOOKUP: Find the new Queue ID from our map
                new_queue_id = queue_map.get(old_queue_id)
                
                if not new_queue_id:
                    print(f"   -> [ERROR] Skipping. Source Queue ID {old_queue_id} not found in map.")
                    continue
                
                new_config = {
                    'QuickConnectType': 'QUEUE',
                    'QueueConfig': {
                        'QueueId': new_queue_id,
                        'ContactFlowId': src_config['QueueConfig']['ContactFlowId'] 
                        # NOTE: ContactFlowId is tricky. Usually QCs point to the "Default Queue Transfer" flow.
                        # For now, we assume it's using a default flow and you'll update it later.
                    }
                }

            elif qc_type == 'PHONE_NUMBER':
                # Direct copy
                new_config = {
                    'QuickConnectType': 'PHONE_NUMBER',
                    'PhoneConfig': {
                        'PhoneNumber': src_config['PhoneConfig']['PhoneNumber']
                    }
                }
            
            else:
                print(f"   -> [WARN] Unknown type {qc_type}, skipping.")
                continue

            # 5. Create in Target
            target_client.create_quick_connect(
                InstanceId=config.TARGET_INSTANCE_ID,
                Name=qc_name,
                Description=details.get('Description', ''),
                QuickConnectConfig=new_config
            )
            print(f"   -> SUCCESS: Created '{qc_name}'")
            time.sleep(0.5) # Rate limiting

        except ClientError as e:
            print(f"   -> AWS ERROR: {e}")
        except Exception as e:
            print(f"   -> SYSTEM ERROR: {e}")

if __name__ == '__main__':
    # 1. Load the Queue Map
    q_map = load_queue_map()
    
    # 2. Run Migration
    migrate_quick_connects(q_map)
    
    print("\nDone.")
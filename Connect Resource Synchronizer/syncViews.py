import boto3
import json
import time
from botocore.exceptions import ClientError
import config

# --- SETUP SESSIONS ---
source_client = boto3.Session(profile_name=config.SOURCE_PROFILE, region_name=config.SOURCE_REGION).client('connect')
target_client = boto3.Session(profile_name=config.TARGET_PROFILE, region_name=config.TARGET_REGION).client('connect')

def get_all_views(client, instance_id):
    """Paginate through all Views in the instance"""
    results = []
    paginator = client.get_paginator('list_views')
    for page in paginator.paginate(InstanceId=instance_id):
        results.extend(page.get('ViewsSummaryList', []))
    return results

def migrate_views():
    print("\n--- Migrating Views (Step-by-Step Guides) ---")
    
    # 1. Get Source Views
    source_views = get_all_views(source_client, config.SOURCE_INSTANCE_ID)
    
    # 2. Get Target Views to prevent duplicate errors
    target_views = get_all_views(target_client, config.TARGET_INSTANCE_ID)
    target_view_names = {v['Name']: v['Id'] for v in target_views}
    
    view_id_map = {}

    for src_view in source_views:
        v_name = src_view['Name']
        src_id = src_view['Id']

        if v_name in target_view_names:
            print(f"[SKIP] View '{v_name}' already exists. Mapping ID.")
            view_id_map[src_id] = target_view_names[v_name]
            continue
            
        print(f"[PROCESS] Migrating View '{v_name}'...")

        try:
            # 3. Get full details (We need the 'Content' / 'Template')
            details = source_client.describe_view(
                InstanceId=config.SOURCE_INSTANCE_ID, 
                ViewId=src_id
            )['View']
            
            content = details['Content']
            status = details['Status']
            description = details.get('Description', '')

            # 4. Create in Target
            resp = target_client.create_view(
                InstanceId=config.TARGET_INSTANCE_ID,
                Name=v_name,
                Description=description,
                Status=status,
                Content=content
            )
            
            new_id = resp['View']['Id']
            view_id_map[src_id] = new_id
            print(f"   -> SUCCESS: Created View '{v_name}' with status {status}")
            
            time.sleep(0.5) # Protect against throttling

        except ClientError as e:
            print(f"   -> AWS ERROR on {v_name}: {e}")
        except KeyError as e:
            print(f"   -> DATA ERROR: Missing expected key {e} in View '{v_name}'")

    return view_id_map

if __name__ == '__main__':
    view_mapping = migrate_views()
    
    # Save the map! We will absolutely need this for Contact Flows.
    with open(config.VIEW_MAP_FILE, 'w') as f:
        json.dump(view_mapping, f, indent=4)
        
    print(f"\nDone. View map saved to {config.VIEW_MAP_FILE}")
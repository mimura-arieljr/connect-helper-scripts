import boto3
import json
import time
import config
from botocore.exceptions import ClientError

# --- SETUP SESSIONS ---
source_client = boto3.Session(profile_name=config.SOURCE_PROFILE, region_name=config.SOURCE_REGION).client('connect')
target_client = boto3.Session(profile_name=config.TARGET_PROFILE, region_name=config.TARGET_REGION).client('connect')

def get_all_resources(client, method, list_key, **kwargs):
    """Generic pagination helper."""
    results = []
    paginator = client.get_paginator(method)
    for page in paginator.paginate(**kwargs):
        results.extend(page.get(list_key, []))
    return results

def load_json_map(filename):
    try:
        with open(filename, 'r') as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"CRITICAL: Could not find {filename}.")
        exit(1)

def build_security_profile_map():
    """Builds a dynamic mapping of Old Security Profile IDs to New Security Profile IDs based on their Name."""
    print("Building Security Profile Map...")
    
    # 1. Get Source Profiles: Map Old ID -> Name
    src_sps = get_all_resources(source_client, 'list_security_profiles', 'SecurityProfileSummaryList', InstanceId=config.SOURCE_INSTANCE_ID)
    source_id_to_name = {sp['Id']: sp['Name'] for sp in src_sps}
    
    # 2. Get Target Profiles: Map Name -> New ID
    tgt_sps = get_all_resources(target_client, 'list_security_profiles', 'SecurityProfileSummaryList', InstanceId=config.TARGET_INSTANCE_ID)
    target_name_to_id = {sp['Name']: sp['Id'] for sp in tgt_sps}
    
    # 3. Combine: Old ID -> New ID
    sp_id_map = {}
    for old_id, name in source_id_to_name.items():
        if name in target_name_to_id:
            sp_id_map[old_id] = target_name_to_id[name]
        else:
            print(f"   -> [WARNING] Security Profile '{name}' not found in target instance!")
            
    return sp_id_map

def migrate_users(routing_map, security_map):
    print("\n--- Migrating Users ---")
    
    # 1. List Source Users
    source_users = get_all_resources(source_client, 'list_users', 'UserSummaryList', InstanceId=config.SOURCE_INSTANCE_ID)
    
    # 2. List Target Users (to avoid duplicates)
    target_users = get_all_resources(target_client, 'list_users', 'UserSummaryList', InstanceId=config.TARGET_INSTANCE_ID)
    target_usernames = {u['Username'] for u in target_users}
    
    for src_user_summary in source_users:
        username = src_user_summary['Username']
        user_id = src_user_summary['Id']
        
        if username in target_usernames:
            print(f"[SKIP] User '{username}' already exists in target.")
            continue
            
        print(f"[PROCESS] Migrating user '{username}'...")
        
        # 3. Get Full User Details
        details = source_client.describe_user(InstanceId=config.SOURCE_INSTANCE_ID, UserId=user_id)['User']
        
        # --- DEPENDENCY MAPPING ---
        
        # A. Map Routing Profile
        old_rp_id = details['RoutingProfileId']
        new_rp_id = routing_map.get(old_rp_id)
        if not new_rp_id:
            print(f"   -> [ERROR] Skipping {username}: Routing Profile {old_rp_id} not found in map.")
            continue
            
        # B. Map Security Profiles (Users can have multiple!)
        new_sp_ids = []
        for old_sp_id in details['SecurityProfileIds']:
            new_sp_id = security_map.get(old_sp_id)
            if new_sp_id:
                new_sp_ids.append(new_sp_id)
            else:
                print(f"   -> [WARN] Dropping unmapped security profile for {username}")
                
        if not new_sp_ids:
            print(f"   -> [ERROR] Skipping {username}: No valid security profiles found.")
            continue

        # 4. Create in Target
        try:
            target_client.create_user(
                InstanceId=config.TARGET_INSTANCE_ID,
                Username=details['Username'],
                IdentityInfo=details.get('IdentityInfo', {}),
                PhoneConfig=details['PhoneConfig'],
                RoutingProfileId=new_rp_id,
                SecurityProfileIds=new_sp_ids
            )
            print(f"   -> SUCCESS: Created {username}")
            
            time.sleep(0.5) 
            
        except target_client.exceptions.DuplicateResourceException:
            print(f"   -> EXISTS: User '{username}' already exists.")
        except ClientError as e:
            print(f"   -> AWS ERROR: {e}")

if __name__ == '__main__':
    # 1. Load the routing map from the previous script
    rp_mapping = load_json_map(config.ROUTING_PROFILE_MAP_FILE)
    
    # 2. Dynamically build the security profile map
    sp_mapping = build_security_profile_map()
    
    # 3. Run the migration
    migrate_users(rp_mapping, sp_mapping)
    
    print("\nUser Migration Complete.")
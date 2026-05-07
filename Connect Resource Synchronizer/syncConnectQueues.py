import boto3
import json
import time
import config
from botocore.exceptions import ClientError

# --- SETUP SESSIONS ---
source_session = boto3.Session(profile_name=config.SOURCE_PROFILE, region_name=config.SOURCE_REGION)
source_client = source_session.client('connect')

target_session = boto3.Session(profile_name=config.TARGET_PROFILE, region_name=config.TARGET_REGION)
target_client = target_session.client('connect')

def get_all_resources(client, method, list_key, **kwargs):
    """Generic pagination helper to get all items from a list API."""
    results = []
    paginator = client.get_paginator(method)
    for page in paginator.paginate(**kwargs):
        results.extend(page.get(list_key, []))
    return results

def migrate_hours_of_operation():
    """
    Ensures all Hours of Operation (HoO) from Source exist in Target.
    Returns a dict mapping: {Source_HoO_Id: Target_HoO_Id}
    """
    print("--- Phase 1: Syncing Hours of Operation ---")
    
    # 1. Get all Source HoOs
    source_hoos = get_all_resources(source_client, 'list_hours_of_operations', 'HoursOfOperationSummaryList', InstanceId=config.SOURCE_INSTANCE_ID)
    
    # 2. Get all Target HoOs (to check for existence)
    target_hoos = get_all_resources(target_client, 'list_hours_of_operations', 'HoursOfOperationSummaryList', InstanceId=config.TARGET_INSTANCE_ID)
    target_hoo_map = {hoo['Name']: hoo['Id'] for hoo in target_hoos}
    
    id_map = {}

    for src_hoo in source_hoos:
        name = src_hoo['Name']
        src_id = src_hoo['Id']
        
        if name in target_hoo_map:
            print(f"[SKIP] HoO '{name}' already exists in target.")
            id_map[src_id] = target_hoo_map[name]
        else:
            print(f"[CREATE] Migrating HoO '{name}'...")
            # Fetch full details to get the Config (Time/Day settings)
            details = source_client.describe_hours_of_operation(InstanceId=config.SOURCE_INSTANCE_ID, HoursOfOperationId=src_id)
            config = details['HoursOfOperation']['Config']
            desc = details['HoursOfOperation'].get('Description', '')
            
            try:
                resp = target_client.create_hours_of_operation(
                    InstanceId=config.TARGET_INSTANCE_ID,
                    Name=name,
                    Description=desc,
                    TimeZone=details['HoursOfOperation']['TimeZone'],
                    Config=config
                )
                new_id = resp['HoursOfOperationId']
                id_map[src_id] = new_id
                print(f"   -> Created with ID: {new_id}")
            except ClientError as e:
                print(f"   -> ERROR creating HoO {name}: {e}")

    return id_map

def migrate_queues(hoo_map):
    """
    Migrates Queues, updating their HoO dependency using the hoo_map.
    """
    print("\n--- Phase 2: Syncing Queues ---")
    
    # 1. Get all Source Queues
    source_queues = get_all_resources(source_client, 'list_queues', 'QueueSummaryList', InstanceId=config.SOURCE_INSTANCE_ID, QueueTypes=['STANDARD'])
    
    # 2. Get Target Queues to prevent duplicates
    target_queues = get_all_resources(target_client, 'list_queues', 'QueueSummaryList', InstanceId=config.TARGET_INSTANCE_ID, QueueTypes=['STANDARD'])
    target_queue_names = {q['Name'] for q in target_queues}
    
    queue_id_map = {}

    for src_queue in source_queues:
        q_name = src_queue['Name']
        src_id = src_queue['Id']

        if q_name in target_queue_names:
            print(f"[SKIP] Queue '{q_name}' already exists.")
            # We can't easily get the ID of the existing one without looking it up, 
            # but for this script we just skip creation.
            continue
        
        print(f"[CREATE] Migrating Queue '{q_name}'...")
        
        # Get full details (MaxContacts, OutboundConfig, etc.)
        q_details = source_client.describe_queue(InstanceId=config.SOURCE_INSTANCE_ID, QueueId=src_id)['Queue']
        
        # --- CRITICAL: DEPENDENCY MAPPING ---
        old_hoo_id = q_details.get('HoursOfOperationId')
        new_hoo_id = hoo_map.get(old_hoo_id)
        
        if not new_hoo_id:
            print(f"   -> [WARNING] skipped. Could not find mapped HoO ID for {old_hoo_id}")
            continue

        # Prepare arguments for creation
        create_args = {
            'InstanceId': config.TARGET_INSTANCE_ID,
            'Name': q_name,
            'Description': q_details.get('Description', ''),
            'HoursOfOperationId': new_hoo_id,
            'MaxContacts': q_details.get('MaxContacts', 0)
        }

        # Handle Outbound Caller Config (OPTIONAL)
        # NOTE: This often fails if the Phone Number doesn't exist in the target instance yet.
        # We try to copy it, but if the number isn't there, we strip it to allow queue creation.
        if 'OutboundCallerConfig' in q_details:
            ob_config = q_details['OutboundCallerConfig']
            # We might need logic here to map OutboundCallerIdNumberId if those IDs changed too!
            # For safety, we often exclude this or log a warning to update it manually.
            # create_args['OutboundCallerConfig'] = ob_config 
            pass 

        try:
            resp = target_client.create_queue(**create_args)
            new_queue_id = resp['QueueId']
            queue_id_map[src_id] = new_queue_id
            print(f"   -> Created. Old ID: {src_id} -> New ID: {new_queue_id}")
            
            # Rate limiting safety
            time.sleep(0.5) 
            
        except ClientError as e:
            print(f"   -> ERROR creating queue {q_name}: {e}")

    return queue_id_map

if __name__ == '__main__':
    # 1. Migrate dependencies first
    hoo_mapping = migrate_hours_of_operation()
    
    # 2. Migrate queues using the dependency map
    queue_mapping = migrate_queues(hoo_mapping)
    
    # 3. Save the map for future use (e.g. updating Contact Flows)
    with open(config.QUEUE_MIGRATION_MAP_FILE, 'w') as f:
        json.dump(queue_mapping, f, indent=4)
    
    print(f"\nMigration Complete. ID Mapping saved to {config.QUEUE_MIGRATION_MAP_FILE}")
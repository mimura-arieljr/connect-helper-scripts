import boto3
import json
import config

source_client = boto3.Session(profile_name=config.SOURCE_PROFILE, region_name=config.SOURCE_REGION).client('connect')
target_client = boto3.Session(profile_name=config.TARGET_PROFILE, region_name=config.TARGET_REGION).client('connect')

def get_all_hoos(client, instance_id):
    results = []
    paginator = client.get_paginator('list_hours_of_operations')
    for page in paginator.paginate(InstanceId=instance_id):
        results.extend(page.get('HoursOfOperationSummaryList', []))
    return results

def map_hoos():
    print("\n--- Mapping Hours of Operation ---")
    source_hoos = get_all_hoos(source_client, config.SOURCE_INSTANCE_ID)
    target_hoos = get_all_hoos(target_client, config.TARGET_INSTANCE_ID)
    
    target_dict = {h['Name']: h['Id'] for h in target_hoos}
    hoo_map = {}

    for src in source_hoos:
        name = src['Name']
        if name in target_dict:
            hoo_map[src['Id']] = target_dict[name]
        else:
            print(f"[WARN] HOO '{name}' not found in target. Did Phase 1 fail?")
            
    return hoo_map

if __name__ == '__main__':
    mapping = map_hoos()
    with open(config.HOO_MAP_FILE, 'w') as f:
        json.dump(mapping, f, indent=4)
    print(f"Done. Saved to {config.HOO_MAP_FILE}")
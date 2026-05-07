import boto3
import json
import time
from botocore.exceptions import ClientError
import config

# --- LOAD PREVIOUS MAPS ---

def load_map(filename):
    try:
        with open(filename, 'r') as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"[WARN] {filename} not found. Skipping those replacements.")
        return {}


queue_map = load_map(config.QUEUE_MIGRATION_MAP_FILE)
routing_map = load_map(config.ROUTING_PROFILE_MAP_FILE)
prompt_map = load_map(config.PROMPT_MAP_FILE)
hoo_map = load_map(config.HOO_MAP_FILE)
# If we created a view map, we can load it here too:

# --- SETUP SESSIONS & CLIENTS ---
source_session = boto3.Session(
    profile_name=config.SOURCE_PROFILE, region_name=config.SOURCE_REGION)
source_client = source_session.client('connect')

target_session = boto3.Session(
    profile_name=config.TARGET_PROFILE, region_name=config.TARGET_REGION)
target_client = target_session.client('connect')


def get_all_modules(client, instance_id):
    results = []
    paginator = client.get_paginator('list_contact_flow_modules')
    
    for page in paginator.paginate(InstanceId=instance_id):
        results.extend(page.get('ContactFlowModulesSummaryList', []))
    return results


def migrate_modules():

    print("\n--- Phase 1: Mapping Existing Modules & Creating Placeholders ---")
    
    source_modules = get_all_modules(source_client, config.SOURCE_INSTANCE_ID)
    target_modules = get_all_modules(target_client, config.TARGET_INSTANCE_ID)

    target_module_dict = {m['Name']: m for m in target_modules}
    module_id_map = {}
    modules_to_update = set()

    for src in source_modules:
        name = src['Name']
        src_id = src['Id']

        if name in target_module_dict:
            print(
                f"[SKIP] Module '{name}' already exists. Mapping ID but skipping JSON update.")
            module_id_map[src_id] = target_module_dict[name]['Id']
        else:
            print(f"[CREATE] Placeholder for Module '{name}'...")
            try:
                # Creates an empty module placeholder
                resp = target_client.create_contact_flow_module(
                    InstanceId=config.TARGET_INSTANCE_ID,
                    Name=name,
                    Description=f"Migrated from {config.SOURCE_INSTANCE_ID}",
                    Content='{"Version":"2019-10-30","StartAction":"1234","Actions":[{"Identifier":"1234","Type":"DisconnectParticipant","Parameters":{},"Transitions":{}}],"Settings":{"InputParameters":[],"OutputParameters":[],"Transitions":[]}}'
                )
                module_id_map[src_id] = resp['Id']

                # Flag for Phase 2 processing
                modules_to_update.add(src_id)
                time.sleep(0.5)

            except ClientError as e:
                print(f"   -> ERROR creating module placeholder: {e}")

    print("\n--- Phase 2: Translating JSON and Updating ---")

    replacements = {
        config.SOURCE_ACCOUNT_ID: config.TARGET_ACCOUNT_ID,
        config.SOURCE_INSTANCE_ID: config.TARGET_INSTANCE_ID,
    }

    # Modules can contain queues, prompts, hoos, etc., so we inject all maps
    replacements.update(queue_map)
    replacements.update(routing_map)
    replacements.update(prompt_map)
    replacements.update(hoo_map)
    replacements.update(module_id_map)

    for src in source_modules:
        name = src['Name']
        src_id = src['Id']
        if src_id not in modules_to_update:
            continue
        target_id = module_id_map.get(src_id)

        if not target_id:
            continue
        print(f"[PROCESS] Translating and Updating '{name}'...")
        
        try:

            details = source_client.describe_contact_flow_module(
                InstanceId=config.SOURCE_INSTANCE_ID, ContactFlowModuleId=src_id)['ContactFlowModule']
            content = details.get('Content')

            if not content:
                print(f"   -> [SKIP] No content found for {name}.")
                continue

            for old_str, new_str in replacements.items():
                content = content.replace(old_str, new_str)

            target_client.update_contact_flow_module_content(
                InstanceId=config.TARGET_INSTANCE_ID,
                ContactFlowModuleId=target_id,
                Content=content
            )

            print(f"   -> SUCCESS: Content updated.")
            time.sleep(0.5)

        except ClientError as e:
            error_code = e.response['Error']['Code']
            print(
                f"   -> [FAILED TO UPDATE] {error_code}: {e.response['Error']['Message']}")

    return module_id_map


if __name__ == '__main__':
    final_module_map = migrate_modules()
    
    with open(config.MODULE_MAP_FILE, 'w') as f:
        json.dump(final_module_map, f, indent=4)
    print(
        f"\nMigration Complete. Module map saved to {config.MODULE_MAP_FILE}")

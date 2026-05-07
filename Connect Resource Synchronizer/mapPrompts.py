import boto3
import json
import config

# --- SETUP SESSIONS ---
source_client = boto3.Session(profile_name=config.SOURCE_PROFILE, region_name=config.SOURCE_REGION).client('connect')
target_client = boto3.Session(profile_name=config.TARGET_PROFILE, region_name=config.TARGET_REGION).client('connect')

def get_all_prompts(client, instance_id):
    results = []
    paginator = client.get_paginator('list_prompts')
    for page in paginator.paginate(InstanceId=instance_id):
        results.extend(page.get('PromptSummaryList', []))
    return results

def map_prompts():
    print("\n--- Mapping System & Custom Prompts ---")
    
    source_prompts = get_all_prompts(source_client, config.SOURCE_INSTANCE_ID)
    target_prompts = get_all_prompts(target_client, config.TARGET_INSTANCE_ID)
    
    # Create a dictionary of Target Prompts: { "Name": "Arn" }
    target_prompt_dict = {p['Name']: p['Arn'] for p in target_prompts}
    
    prompt_arn_map = {}
    missing_prompts = []

    for src in source_prompts:
        name = src['Name']
        src_arn = src['Arn']
        
        if name in target_prompt_dict:
            prompt_arn_map[src_arn] = target_prompt_dict[name]
        else:
            missing_prompts.append(name)
            
    print(f"Successfully mapped {len(prompt_arn_map)} prompts.")
    
    if missing_prompts:
        print("\n[WARNING] The following prompts exist in Source but NOT in Target:")
        for mp in missing_prompts:
            print(f"  - {mp}")
        print("If your Contact Flows use these, they will fail to publish!")

    return prompt_arn_map

if __name__ == '__main__':
    mapping = map_prompts()
    
    with open(config.PROMPT_MAP_FILE, 'w') as f:
        json.dump(mapping, f, indent=4)
        
    print(f"\nDone. Prompt ARN map saved to {config.PROMPT_MAP_FILE}")
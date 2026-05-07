import boto3
import json
import config
import time

# --- SETUP ---
source_client = boto3.Session(
    profile_name=config.SOURCE_PROFILE, region_name=config.SOURCE_REGION).client('connect')
target_client = boto3.Session(
    profile_name=config.TARGET_PROFILE, region_name=config.TARGET_REGION).client('connect')


def load_queue_map():
    with open(config.QUEUE_MIGRATION_MAP_FILE, 'r') as f:
        return json.load(f)


def chunk_list(lst, n):
    """Yield successive n-sized chunks from lst."""
    for i in range(0, len(lst), n):
        yield lst[i:i + n]


def migrate_routing_profiles(queue_map):
    print("\n--- Migrating Routing Profiles ---")

    source_profiles = source_client.list_routing_profiles(
        InstanceId=config.SOURCE_INSTANCE_ID)['RoutingProfileSummaryList']
    routing_map = {}

    for src_prof in source_profiles:
        p_name = src_prof['Name']
        p_id = src_prof['Id']

        print(f"Processing '{p_name}'...")

        details = source_client.describe_routing_profile(
            InstanceId=config.SOURCE_INSTANCE_ID,
            RoutingProfileId=p_id
        )['RoutingProfile']

        queue_configs = source_client.list_routing_profile_queues(
            InstanceId=config.SOURCE_INSTANCE_ID,
            RoutingProfileId=p_id
        )['RoutingProfileQueueConfigSummaryList']

        new_queue_configs = []
        old_outbound_q = details['DefaultOutboundQueueId']
        new_outbound_q = queue_map.get(old_outbound_q)

        if not new_outbound_q:
            print(f"   -> SKIPPING: Could not find new ID for Default Outbound Queue.")
            continue

        for q_conf in queue_configs:
            old_q_id = q_conf['QueueId']
            new_q_id = queue_map.get(old_q_id)

            if not new_q_id:
                continue

            new_queue_configs.append({
                'QueueReference': {'QueueId': new_q_id, 'Channel': q_conf['Channel']},
                'Priority': q_conf['Priority'],
                'Delay': q_conf['Delay']
            })

        # --- Split queues into initial (max 10) and the rest to avoid API limits ---
        initial_queues = new_queue_configs[:10]
        remaining_queues = new_queue_configs[10:]

        try:
            # 1. Create with the first 10 queues
            resp = target_client.create_routing_profile(
                InstanceId=config.TARGET_INSTANCE_ID,
                Name=p_name,
                Description=details.get('Description', ''),
                DefaultOutboundQueueId=new_outbound_q,
                MediaConcurrencies=details['MediaConcurrencies'],
                QueueConfigs=initial_queues
            )
            new_id = resp['RoutingProfileId']
            routing_map[p_id] = new_id
            print(
                f"   -> SUCCESS: Created with ID {new_id} ({len(initial_queues)} queues attached)")
            time.sleep(0.5)

            # 2. Associate the rest in batches of 10
            if remaining_queues:
                batches = list(chunk_list(remaining_queues, 10))
                for idx, batch in enumerate(batches):
                    print(
                        f"   -> Attaching remaining batch {idx+1}/{len(batches)}...")
                    target_client.associate_routing_profile_queues(
                        InstanceId=config.TARGET_INSTANCE_ID,
                        RoutingProfileId=new_id,
                        QueueConfigs=batch
                    )
                    time.sleep(0.5)  # Prevent Rate Exceeded errors

        except target_client.exceptions.DuplicateResourceException:
            print(f"   -> EXISTS: Profile '{p_name}' already exists.")
        except Exception as e:
            print(f"   -> ERROR: {e}")

    return routing_map


if __name__ == '__main__':
    q_map = load_queue_map()
    rp_map = migrate_routing_profiles(q_map)

    with open(config.ROUTING_PROFILE_MAP_FILE, 'w') as f:
        json.dump(rp_map, f, indent=4)

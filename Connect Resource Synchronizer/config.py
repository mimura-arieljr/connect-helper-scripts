# --- AWS CONNECT INSTANCE CONFIGURATION ---

# Source AWS Connect Instance
SOURCE_PROFILE = 'lmg-nonprod'
SOURCE_REGION = 'ap-southeast-2'
SOURCE_INSTANCE_ID = 'e4c0c7ea-1323-43dc-8aec-391d4b0c57c1'
SOURCE_ACCOUNT_ID = '490874680188'

# SOURCE_PROFILE = 'contacx-dev'
# SOURCE_REGION = 'ap-southeast-2'
# SOURCE_INSTANCE_ID = '9e051220-c92f-45cc-bfaa-410eef581028'
# SOURCE_ACCOUNT_ID = '520788352746'

# Target AWS Connect Instance
# TARGET_PROFILE = 'polyaire-dev'
# TARGET_REGION = 'ap-southeast-2'
# TARGET_INSTANCE_ID = 'f46d1855-26c2-4af6-b325-45ca8ae75595'
# TARGET_ACCOUNT_ID = '292187656684'


# --- MAPPING FILE CONFIGURATION ---

# Names of the map files used for resource synchronization
ROUTING_PROFILE_MAP_FILE = 'routing_profile_map.json'
QUEUE_MIGRATION_MAP_FILE = 'queue_migration_map.json'
FLOW_MAP_FILE = 'flow_map.json'
MODULE_MAP_FILE = 'module_map.json'
PROMPT_MAP_FILE = 'prompt_map.json'
HOO_MAP_FILE = 'hoo_map.json'
AGENT_STATUS_MAP_FILE = 'agent_status_map.json'
VIEW_MAP_FILE = 'view_map.json'



# --- AWS CONNECT INSTANCE CONFIGURATION ---

# Source AWS Connect Instance
SOURCE_PROFILE = 'maurice-blackburn-nonprod'
SOURCE_REGION = 'ap-southeast-2'
SOURCE_INSTANCE_ID = '4b98940b-8017-410d-9d2d-450e7d94c286'
SOURCE_ACCOUNT_ID = '881862422520'

# SOURCE_PROFILE = 'contacx-dev'
# SOURCE_REGION = 'ap-southeast-2'
# SOURCE_INSTANCE_ID = '9e051220-c92f-45cc-bfaa-410eef581028'
# SOURCE_ACCOUNT_ID = '520788352746'

# Target AWS Connect Instance
TARGET_PROFILE = 'maurice-blackburn-prod'
TARGET_REGION = 'ap-southeast-2'
TARGET_INSTANCE_ID = '59a2b765-c33b-4627-8db4-222e4b0c6048'
TARGET_ACCOUNT_ID = '526081839332'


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



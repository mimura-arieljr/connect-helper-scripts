# AWS Connect Resource Synchronizer

This collection of Python scripts helps to synchronize various resources (Users, Queues, Routing Profiles, etc.) between two different Amazon Connect instances. It is useful for migrating configurations from a development environment to a production environment.


## Requirements

*   **Python 3:** The scripts are written in Python 3.
*   **Boto3:** The AWS SDK for Python. You can install it using pip:
    ```bash
    pip install boto3
    ```
*   **AWS Credentials:** You must have your AWS credentials configured. The scripts use named profiles. You should have at least two profiles configured in your `~/.aws/config` and `~/.aws/credentials` files, one for the source account and one for the target account.

## How to Run

1.  **Configure Scripts:** Ensure that the `config.py` has been modified.
    *   `SOURCE_PROFILE`: The name of your AWS CLI profile for the source Connect instance.
    *   `SOURCE_REGION`: The AWS region of the source instance.
    *   `SOURCE_INSTANCE_ID`: The instance ID of the source Amazon Connect instance.
    *   `TARGET_PROFILE`: The name of your AWS CLI profile for the target Connect instance.
    *   `TARGET_REGION`: The AWS region of the target instance.
    *   `TARGET_INSTANCE_ID`: The instance ID of the target Amazon Connect instance.

2.  **Execution Order:** The scripts have dependencies and should be run in a specific order to build the necessary mapping files. A logical order would be:
    1. Run `syncConnectQueues.py` -> This syncs the Queues and Hours of operations. Outputs `queue_migration_map.json`
    2. Run `mapHoo.py` -> Does the mapping of HoO from source and target connect instances. Outputs `hoo_map.json`
    3. Run `syncRoutingProfiles.py`
    4. Run `syncQuickConnect.py`
    5. Sync the Security Profiles manually. Since most of the time, there are just a few, it would be safer to create this manually.
    6. Usually, there is no custom Agent status. But if there is, we can just run `syncAgentStatuses.py`
    7. Run `syncUsers.py` 
        - Assumptions: * Identity Management is handled via SAML/SSO (script does not generate or migrate passwords).
        - Agent Hierarchies are not used (flat structure).
        - No Overwrites: Skips users if the Username/Email already exists.
        - Dropped Profiles: If a source user's Security Profile is missing in the target, that specific profile is dropped from their Dev configuration.
    8. Run `syncViews.py`, if there is any ->
    9. Run `syncFlowModules.py`, if there is any -> 
    10. Sync Contact Flows
        1. Before syncing the contact flows, we must ensure that we have also mirrored all the prompts and HoOs. If there are prompts/HoOs existing in source but not in the target, and is being used by a contact flow, they will fail to publish. Run the script `mapPropmpts.py` and `mapHoo.py` to create a mapping of the source to target prompt ARNs 
        2. Ensure that we now have a complete arsenal of map files: (output of all scripts above)
        - `queue_migration_map.json`
        - `routing_profile_map.json`
        - `prompt_map.json`
        - `hoo_map.json`
        - `module_map.json` (if there’s any)
        c. Once everything is in place, we can start running the `syncContactFlows.py` script. Make sure that all config has been modified
    11. It is expected that some contact flows will not be synced and have to be manually created. There may also be instances that some external resources (lambdas, lex bots, etc) will not be mapped. This has to be updated manually. 

3.  **Run a Script:** Execute a script from your terminal using Python.

    ```bash
    python syncUsers.py
    ```

**Disclaimer:** These scripts perform write operations. It is highly recommended to test them in a non-production environment first. Always back up your configurations before running these scripts on a production instance.

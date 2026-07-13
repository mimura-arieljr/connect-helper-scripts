import boto3
import config

def verify_instance(label, profile, region, expected_instance_id, expected_account_id):
    print(f"\n{'='*60}")
    print(f"  {label}")
    print(f"{'='*60}")
    print(f"  Profile  : {profile}")
    print(f"  Region   : {region}")
    print(f"  Expected Instance ID  : {expected_instance_id}")
    print(f"  Expected Account ID   : {expected_account_id}")
    print(f"  {'─'*54}")

    try:
        session = boto3.Session(profile_name=profile, region_name=region)

        # Verify account identity
        sts = session.client('sts')
        identity = sts.get_caller_identity()
        actual_account = identity['Account']
        account_match = actual_account == expected_account_id
        print(f"  Caller Identity:")
        print(f"    Account : {actual_account}  {'✓ MATCH' if account_match else '✗ MISMATCH (expected ' + expected_account_id + ')'}")
        print(f"    User ARN: {identity['Arn']}")

        # Verify Connect instance
        connect = session.client('connect')
        response = connect.describe_instance(InstanceId=expected_instance_id)
        instance = response['Instance']

        instance_id_match = instance['Id'] == expected_instance_id
        print(f"  Connect Instance:")
        print(f"    ID     : {instance['Id']}  {'✓ MATCH' if instance_id_match else '✗ MISMATCH'}")
        print(f"    Alias  : {instance.get('InstanceAlias', '(none)')}")
        print(f"    Status : {instance['InstanceStatus']}")
        print(f"    ARN    : {instance['Arn']}")

        all_ok = account_match and instance_id_match
        print(f"\n  Result: {'✓ ALL CHECKS PASSED' if all_ok else '✗ ONE OR MORE CHECKS FAILED'}")
        return all_ok

    except Exception as e:
        print(f"  ERROR: {e}")
        return False


if __name__ == '__main__':
    source_ok = verify_instance(
        label="SOURCE INSTANCE",
        profile=config.SOURCE_PROFILE,
        region=config.SOURCE_REGION,
        expected_instance_id=config.SOURCE_INSTANCE_ID,
        expected_account_id=config.SOURCE_ACCOUNT_ID,
    )

    target_ok = verify_instance(
        label="TARGET INSTANCE",
        profile=config.TARGET_PROFILE,
        region=config.TARGET_REGION,
        expected_instance_id=config.TARGET_INSTANCE_ID,
        expected_account_id=config.TARGET_ACCOUNT_ID,
    )

    print(f"\n{'='*60}")
    if source_ok and target_ok:
        print("  OVERALL: ✓ Both instances verified successfully.")
    else:
        print("  OVERALL: ✗ Verification failed — review errors above before proceeding.")
    print(f"{'='*60}\n")

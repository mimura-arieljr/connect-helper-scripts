import boto3
from botocore.exceptions import ClientError

# ── AWS CONFIG ────────────────────────────────────────────────────────────────
INSTANCE_ID  = "e18cd0b2-18df-4772-a4fd-810e37f324a4"  
AWS_REGION   = "ap-southeast-2"
AWS_PROFILE  = "covetrus-prod"
# ─────────────────────────────────────────────────────────────────────────────

# ── OUTPUT CONFIG ─────────────────────────────────────────────────────────────
# Filter by phone number type. Set to None to return all.
# Options: "TOLL_FREE", "DID", "UIFN", "SHARED", "THIRD_PARTY_TF", "THIRD_PARTY_DID"
PHONE_TYPE_FILTER = None

# Filter by ISO country code e.g. "AU", "US". Set to None to return all.
COUNTRY_FILTER = None

# Set to True to print a CSV-friendly format at the end
PRINT_CSV = True
# ─────────────────────────────────────────────────────────────────────────────


def get_client(service):
    session = boto3.Session(profile_name=AWS_PROFILE, region_name=AWS_REGION)
    return session.client(service)


def list_all_phone_numbers(connect):
    """Paginate through all claimed phone numbers for the instance."""
    numbers = []
    kwargs = {"InstanceId": INSTANCE_ID, "MaxResults": 100}

    if PHONE_TYPE_FILTER:
        kwargs["PhoneNumberTypes"] = [PHONE_TYPE_FILTER]
    if COUNTRY_FILTER:
        kwargs["PhoneNumberCountryCodes"] = [COUNTRY_FILTER]

    try:
        while True:
            resp = connect.list_phone_numbers_v2(**kwargs)
            numbers.extend(resp.get("ListPhoneNumbersSummaryList", []))
            next_token = resp.get("NextToken")
            if not next_token:
                break
            kwargs["NextToken"] = next_token
    except ClientError as e:
        print(f"[ERROR] Failed to list phone numbers: {e.response['Error']['Message']}")

    return numbers


def main():
    connect = get_client("connect")

    print(f"\nFetching claimed phone numbers for instance: {INSTANCE_ID}")
    if PHONE_TYPE_FILTER:
        print(f"  Type filter    : {PHONE_TYPE_FILTER}")
    if COUNTRY_FILTER:
        print(f"  Country filter : {COUNTRY_FILTER}")
    print()

    numbers = list_all_phone_numbers(connect)

    if not numbers:
        print("No phone numbers found.")
        return

    # ── Table output ──────────────────────────────────────────────────────────
    col_num     = 20
    col_type    = 16
    col_country = 9
    col_status  = 14
    col_desc    = 30
    col_arn     = 0   # printed last, no padding needed

    header = (
        f"{'PHONE NUMBER':<{col_num}} "
        f"{'TYPE':<{col_type}} "
        f"{'COUNTRY':<{col_country}} "
        f"{'STATUS':<{col_status}} "
        f"{'DESCRIPTION':<{col_desc}} "
        f"ARN"
    )
    print(header)
    print("-" * (len(header) + 20))

    for n in sorted(numbers, key=lambda x: x.get("PhoneNumber", "")):
        phone   = n.get("PhoneNumber", "N/A")
        ptype   = n.get("PhoneNumberType", "N/A")
        country = n.get("PhoneNumberCountryCode", "N/A")
        status  = n.get("PhoneNumberStatus", {}).get("Status", "N/A")
        desc    = n.get("PhoneNumberDescription", "") or ""
        arn     = n.get("PhoneNumberArn", "N/A")

        print(
            f"{phone:<{col_num}} "
            f"{ptype:<{col_type}} "
            f"{country:<{col_country}} "
            f"{status:<{col_status}} "
            f"{desc:<{col_desc}} "
            f"{arn}"
        )

    print(f"\nTotal: {len(numbers)} phone number(s)\n")

    # ── Optional CSV output ───────────────────────────────────────────────────
    if PRINT_CSV:
        print("\n--- CSV ---")
        print("PhoneNumber,Type,Country,Status,Description,Arn")
        for n in sorted(numbers, key=lambda x: x.get("PhoneNumber", "")):
            row = ",".join([
                n.get("PhoneNumber", ""),
                n.get("PhoneNumberType", ""),
                n.get("PhoneNumberCountryCode", ""),
                n.get("PhoneNumberStatus", {}).get("Status", ""),
                f'"{n.get("PhoneNumberDescription", "") or ""}"',
                n.get("PhoneNumberArn", ""),
            ])
            print(row)


if __name__ == "__main__":
    main()
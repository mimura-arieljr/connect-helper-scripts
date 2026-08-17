# Bulk Claim DID Phone Numbers — Design

Date: 2026-08-17

## Purpose

Add a script, `claimPhoneNumbers.py`, for bulk-claiming Voice-channel DID phone
numbers in Amazon Connect. Country and quantity are configurable per entry
(so multiple countries can be claimed in one run), a number prefix is
optional, and each claimed number is assigned to a configurable contact flow
— defaulting to `MBB - 0300 - Reception` for this case.

## Target instance

Reuses the same MB nonprod target as `createQueues.py` / `createHoursOfOperation.py`:

- `INSTANCE_ID = "4b98940b-8017-410d-9d2d-450e7d94c286"`
- `AWS_REGION = "ap-southeast-2"`
- `AWS_PROFILE = "maurice-blackburn-nonprod"`

## Config schema

```python
DRY_RUN = True
DEFAULT_CONTACT_FLOW_NAME = "MBB - 0300 - Reception"
CLAIM_DELAY_SECONDS = 0.5   # pause between claims to respect API rate limits

CLAIM_REQUESTS = [
    # {"CountryCode": "AU", "Quantity": 5, "Prefix": None, "ContactFlowName": None, "Description": None, "Tags": {}},
]
```

Fields per `CLAIM_REQUESTS` entry:

- `CountryCode` (required) — ISO alpha-2, e.g. `"AU"`.
- `Quantity` (required) — how many DID numbers to claim for this entry.
- `Prefix` (optional) — passed to AWS's search as `PhoneNumberPrefix` (must
  start with `+<country calling code>`, e.g. `"+612"`); `None`/omitted
  searches the whole country.
- `ContactFlowName` (optional) — falls back to `DEFAULT_CONTACT_FLOW_NAME` if
  unset.
- `Description` / `Tags` (optional) — passed through to `claim_phone_number`.

`PhoneNumberType` is hardcoded to `"DID"`. Flow association uses
`ResourceType="VOICE_PHONE_NUMBER"` via the `AssociateFlow` API — this is
what makes the claim Voice-channel; no separate "channel" config field is
needed.

## Core flow

1. **Preflight**: for every unique contact flow name referenced across
   `CLAIM_REQUESTS`, resolve it to an ID via `list_contact_flows` (paginated,
   cached). If a name doesn't resolve, that entire country entry is skipped
   with an `[ERROR]` — no numbers are claimed for it, since claiming costs
   money and unroutable numbers aren't useful.
2. **Per entry**: paginate `search_available_phone_numbers` (`InstanceId`,
   `PhoneNumberCountryCode`, `PhoneNumberType="DID"`, optional
   `PhoneNumberPrefix`) until `Quantity` numbers are collected or results are
   exhausted (prints a `[WARN]` shortfall if fewer are available than
   requested).
3. **Per number**: if `DRY_RUN`, print what would happen and stop there.
   Otherwise call `claim_phone_number`, then `associate_flow` to attach the
   resolved contact flow. A short sleep (`CLAIM_DELAY_SECONDS`) runs between
   claims, with retry/backoff on throttling errors.

## Error handling

- Missing/invalid contact flow → skip entire country entry, no claims made
  (validated up front in the preflight step).
- Claim succeeds but `associate_flow` fails → number stays claimed, printed
  as `[WARN]` (not rolled back) — claimed-but-unassigned numbers are fixed up
  manually later rather than auto-released, since a second automatic API call
  on failure could itself fail.
- Throttling (`ThrottlingException`) → retry with exponential backoff, up to
  3 attempts, before giving up on that number and printing `[ERROR]`.
- Final summary line: `Claimed: X | Assigned: Y | Warnings: Z | Errors: W`,
  matching the style of `createQueues.py`.

## Safety default

`DRY_RUN = True` by default. Claiming DID numbers costs real money per number
and isn't cleanly reversible (only released, not un-billed), so the script
must be explicitly flipped to `DRY_RUN = False` to actually claim anything.

## Testing

No automated tests exist in this repo (none of the sibling scripts have
them). Verification is a `DRY_RUN=True` run against the MB nonprod instance
to confirm the search/preflight/print logic looks right, matching this
repo's existing pattern.

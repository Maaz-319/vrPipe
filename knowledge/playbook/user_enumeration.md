# User Enumeration
vuln_class: user_enumeration

## Description

User enumeration exposes whether an account exists to a caller who has no right to know.
Sign-in, registration, and account recovery can accidentally reveal account existence.
Differences in status codes, response bodies, or response timing can expose the same information.
Generic responses help keep account status private while still giving legitimate users a next step.
Rate limits apply regardless of whether the submitted account exists.
Sensitive recovery information belongs in a verified private channel.

## Attack pattern

1. Register a known ShopAPI customer account.
2. Submit an account recovery request for that known email address.
3. Submit the same recovery request for an unknown email address in the same format.
4. Confirm the secure outcome: both requests return the same public acknowledgment and do not reveal whether either account exists.

## Oracle pattern

A secure recovery endpoint returns the same public acknowledgment for known and unknown accounts.
ShopAPI returns `202 Accepted` with the generic message `If this account is eligible, recovery instructions will be sent.`
The response omits fields such as account identifiers, delivery addresses, and existence flags.
The caller gets a next step without learning whether the submitted email belongs to an account.

## Example spec

This fictional ShopAPI example compares recovery responses for a known account and an unknown account and requires the same generic acknowledgment.

```yaml
version: "1"
id: HW-user-enumeration
name: "user_enumeration: account recovery uses the same response for known and unknown accounts"
actors:
  known_customer: {}
  probe: {}
steps:
  - name: Register the known customer account
    actor: known_customer
    request:
      method: POST
      path: /api/register
      json:
        email: "known_${RUN_ID}@example.com"
        password: shopapi-demo-password
    expect:
      status: [201, 409]
  - name: Request recovery for the known account
    actor: probe
    request:
      method: POST
      path: /api/account/recovery
      json:
        email: "known_${RUN_ID}@example.com"
    expect:
      status: 202
    capture:
      known_message:
        json_path: $.message
  - name: "oracle: unknown account gets the same generic acknowledgment"
    actor: probe
    request:
      method: POST
      path: /api/account/recovery
      json:
        email: "missing_${RUN_ID}@example.com"
    expect:
      status: 202
      json:
        equals:
          $.message: "If this account is eligible, recovery instructions will be sent."
        not_exists:
          - $.account_exists
          - $.user_id
          - $.email
          - $.delivery
  - name: "oracle: known account keeps the same generic acknowledgment"
    actor: probe
    request:
      method: POST
      path: /api/account/recovery
      json:
        email: "known_${RUN_ID}@example.com"
    expect:
      status: 202
      json:
        equals:
          $.message: "If this account is eligible, recovery instructions will be sent."
        not_exists:
          - $.account_exists
          - $.user_id
          - $.email
          - $.delivery
```

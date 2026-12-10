# Unauthorized Password Change
vuln_class: unauthorized_password_change

## Description

Changing a password is a sensitive account operation that requires authorization and proof of identity.
A signed-in session may establish identity without providing enough assurance for a credential change.
The server verifies that the caller is allowed to manage the account and that the required verification is current.
Password recovery follows a separate policy with proof tied to the intended account.
The credential changes only after the required checks succeed.
Security notifications and session handling follow the application's account policy.

## Attack pattern

1. Register and sign in as a victim ShopAPI customer.
2. Register and sign in as a separate attacker ShopAPI customer.
3. As the attacker, attempt to change the victim's password using the attacker's own session.
4. Confirm the secure outcome: the API denies the request, the victim's original password still works, and the attacker-supplied password is not accepted.

## Oracle pattern

A secure password-change endpoint authorizes the target account and requires valid identity proof before making a credential change.
When an attacker tries to change another customer's password, ShopAPI returns `403 Forbidden` with the generic JSON error code `PASSWORD_CHANGE_NOT_ALLOWED`.
The response contains no secrets or credential material.
The victim's original password remains valid, and the attacker-supplied password is not accepted for the victim account.

## Example spec

This fictional ShopAPI example shows an attacker session attempting to change a victim password, then verifies the victim credential was not replaced.

```yaml
version: "1"
id: HW-unauthorized-password-change
name: "unauthorized_password_change: attacker cannot change another customer's password"
actors:
  victim: {}
  attacker: {}
steps:
  - name: Register the victim account
    actor: victim
    request:
      method: POST
      path: /api/register
      json:
        email: "victim_${RUN_ID}@example.com"
        password: shopapi-demo-password
    expect:
      status: [201, 409]
  - name: Register the attacker account
    actor: attacker
    request:
      method: POST
      path: /api/register
      json:
        email: "attacker_${RUN_ID}@example.com"
        password: shopapi-demo-password
    expect:
      status: [201, 409]
  - name: Sign in as the victim
    actor: victim
    request:
      method: POST
      path: /api/login
      json:
        email: "victim_${RUN_ID}@example.com"
        password: shopapi-demo-password
    expect:
      status: 200
    capture:
      victim_token:
        json_path: $.access_token
  - name: Sign in as the attacker
    actor: attacker
    request:
      method: POST
      path: /api/login
      json:
        email: "attacker_${RUN_ID}@example.com"
        password: shopapi-demo-password
    expect:
      status: 200
    capture:
      attacker_token:
        json_path: $.access_token
  - name: "oracle: attacker cannot change the victim password"
    actor: attacker
    request:
      method: POST
      path: /api/account/password-change
      headers:
        Authorization: "Bearer {{ attacker_token }}"
      json:
        account_email: "victim_${RUN_ID}@example.com"
        current_password: shopapi-demo-password
        new_password: attacker-new-password
    expect:
      status: 403
      json:
        equals:
          $.code: PASSWORD_CHANGE_NOT_ALLOWED
        not_exists:
          - $.password
          - $.password_hash
          - $.session_token
  - name: "oracle: victim original password still works"
    actor: victim
    request:
      method: POST
      path: /api/login
      json:
        email: "victim_${RUN_ID}@example.com"
        password: shopapi-demo-password
    expect:
      status: 200
  - name: "oracle: attacker-supplied password is not accepted"
    actor: victim
    request:
      method: POST
      path: /api/login
      json:
        email: "victim_${RUN_ID}@example.com"
        password: attacker-new-password
    expect:
      status: 401
      json:
        not_exists:
          - $.access_token
          - $.password
          - $.password_hash
```

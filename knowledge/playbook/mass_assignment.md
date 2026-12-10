# Mass Assignment
vuln_class: mass_assignment

## Description

Mass assignment occurs when an API copies client-supplied fields into a stored object without checking which fields the caller may change.
Record-level access and field-level access are separate decisions.
A customer may edit their own display preferences while staff controls account administration fields.
An explicit request schema defines which fields are writable for each operation.
When fields have different permissions, the server applies those permissions before saving any changes.
Validation also covers nested objects and bulk updates.

## Attack pattern

1. Register and sign in as a ShopAPI customer.
2. Read the customer's profile to observe the current role value.
3. Send a profile update that changes an allowed display name field and also includes a protected `role` field.
4. Confirm the secure outcome: the API rejects the update or ignores the protected field, and the stored role remains unchanged.

## Oracle pattern

A secure profile update applies only fields that are writable for the caller.
When a request includes a protected field such as `role`, ShopAPI returns `400 Bad Request` with the generic JSON error code `UNSUPPORTED_FIELD`.
The response does not claim the protected change succeeded.
A follow-up profile read shows the original role value is still in place.

## Example spec

This fictional ShopAPI example attempts to change a display name and escalate role in one request, then verifies the role was not changed.

```yaml
version: "1"
id: HW-mass-assignment
name: "mass_assignment: profile update cannot change a protected role field"
actors:
  customer: {}
steps:
  - name: Register the customer account
    actor: customer
    request:
      method: POST
      path: /api/register
      json:
        email: "customer_${RUN_ID}@example.com"
        password: shopapi-demo-password
    expect:
      status: [201, 409]
  - name: Sign in as the customer
    actor: customer
    request:
      method: POST
      path: /api/login
      json:
        email: "customer_${RUN_ID}@example.com"
        password: shopapi-demo-password
    expect:
      status: 200
    capture:
      customer_token:
        json_path: $.access_token
  - name: Read the starting profile
    actor: customer
    request:
      method: GET
      path: /api/profile
      headers:
        Authorization: "Bearer {{ customer_token }}"
    expect:
      status: 200
    capture:
      original_role:
        json_path: $.role
  - name: "oracle: protected role field is rejected"
    actor: customer
    request:
      method: PATCH
      path: /api/profile
      headers:
        Authorization: "Bearer {{ customer_token }}"
      json:
        display_name: "Demo Patron ${RUN_ID}"
        role: admin
    expect:
      status: 400
      json:
        equals:
          $.code: UNSUPPORTED_FIELD
        not_exists:
          - $.role
  - name: "oracle: stored role remains unchanged"
    actor: customer
    request:
      method: GET
      path: /api/profile
      headers:
        Authorization: "Bearer {{ customer_token }}"
    expect:
      status: 200
      json:
        equals:
          $.role: "{{ original_role }}"
        not_exists:
          - $.password
          - $.password_hash
```

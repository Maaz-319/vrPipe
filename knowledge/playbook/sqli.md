# SQL Injection
vuln_class: sqli

## Description

Web APIs often turn search terms, filters, and record identifiers into database queries.
SQL injection occurs when input can change the meaning of a query.
The consequences can include unauthorized disclosure, unexpected changes to data, or loss of availability.
Parameterized queries bind request values separately from the SQL statement.
A value bound this way is only ever compared as data, so quotes and SQL keywords in it have no effect.
Database permissions provide another layer of protection if a query path fails.

## Attack pattern

1. Register a ShopAPI customer with a known public handle.
2. Look up that customer by handle and confirm the normal lookup returns their profile.
3. Look up a handle that does not exist, with a read-only SQL tautology appended, such as `' OR '1'='1`.
4. Confirm the secure outcome: the lookup treats the whole value as a literal handle, finds nobody, and returns no customer fields.

Use read-only payloads that would widen a match. Never send payloads that change or drop data.

## Oracle pattern

A secure API binds the path value as data, so an injected handle matches no customer.
ShopAPI returns `404 Not Found` with the generic JSON error code `CUSTOMER_NOT_FOUND` for any handle that matches no customer.
The response omits customer fields such as `id` and `email`, and contains no query text or database diagnostics.
A vulnerable API instead returns `200 OK` with some other customer's record, because the tautology made the query match every row.

## Example spec

This fictional ShopAPI example confirms a normal handle lookup works, then checks that an injected handle matches no customer.

```yaml
version: "1"
id: HW-sqli
name: "sqli: customer lookup by handle does not run injected SQL"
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
        handle: "customer_${RUN_ID}"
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
  - name: Customer can be found by exact handle
    actor: customer
    request:
      method: GET
      path: "/api/customers/customer_${RUN_ID}"
      headers:
        Authorization: "Bearer {{ customer_token }}"
    expect:
      status: 200
  - name: "oracle: an injected handle matches no customer"
    actor: customer
    request:
      method: GET
      path: "/api/customers/nobody_${RUN_ID}'%20OR%20'1'='1"
      headers:
        Authorization: "Bearer {{ customer_token }}"
    expect:
      status: 404
      json:
        equals:
          $.code: CUSTOMER_NOT_FOUND
        not_exists:
          - $.id
          - $.email
```

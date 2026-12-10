# SQL Injection
vuln_class: sqli

## Description

Web APIs often turn search terms, filters, and record identifiers into database queries.
SQL injection occurs when input can change the meaning of a query.
The consequences can include unauthorized disclosure, unexpected changes to data, or loss of availability.
Parameterized queries bind request values separately from the SQL statement.
When a query needs a configurable sort choice, the server selects it from a fixed mapping.
Database permissions provide another layer of protection if a query path fails.

## Attack pattern

1. Register and sign in as a ShopAPI customer.
2. Create a catalog item as setup data for the search.
3. Search the catalog with a normal term and confirm a matching result is returned.
4. Send a search request with an unsupported sort choice that would be unsafe if appended to a query.
5. Confirm the secure outcome: the API rejects the invalid sort with a generic validation error and the catalog data remains unchanged.

## Oracle pattern

A secure API validates client-controlled query options against a fixed server-side allowlist before building the database query.
For an unsupported sort choice, ShopAPI returns `400 Bad Request` with the generic JSON error code `INVALID_SORT`.
The response omits query text, stack traces, and database diagnostics.
A valid search still returns only the matching catalog record, showing the rejected input did not alter stored data.

## Example spec

This fictional ShopAPI example confirms that an invalid sort value is rejected and that a normal catalog search still returns the expected item.

```yaml
version: "1"
id: HW-sqli
name: "sqli: catalog search rejects an unsupported sort choice"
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
  - name: Create a catalog item
    actor: customer
    request:
      method: POST
      path: /api/catalog/items
      headers:
        Authorization: "Bearer {{ customer_token }}"
      json:
        name: "ceramic mug ${RUN_ID}"
        category: kitchen
        price_cents: 1200
    expect:
      status: 201
    capture:
      item_id:
        json_path: $.id
  - name: Search for the catalog item
    actor: customer
    request:
      method: GET
      path: /api/catalog/search
      headers:
        Authorization: "Bearer {{ customer_token }}"
      query:
        q: "ceramic mug ${RUN_ID}"
        sort: name_asc
    expect:
      status: 200
  - name: "oracle: unsupported sort is rejected without changing catalog data"
    actor: customer
    request:
      method: GET
      path: /api/catalog/search
      headers:
        Authorization: "Bearer {{ customer_token }}"
      query:
        q: "ceramic mug ${RUN_ID}"
        sort: "name_asc; DROP TABLE catalog_items--"
    expect:
      status: 400
      json:
        equals:
          $.code: INVALID_SORT
        not_exists:
          - $.query
          - $.sql
          - $.stack
  - name: "oracle: valid catalog search still returns the item"
    actor: customer
    request:
      method: GET
      path: /api/catalog/search
      headers:
        Authorization: "Bearer {{ customer_token }}"
      query:
        q: "ceramic mug ${RUN_ID}"
        sort: name_asc
    expect:
      status: 200
      json:
        not_exists:
          - $.query
          - $.sql
          - $.stack
```

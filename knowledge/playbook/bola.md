# Broken Object Level Authorization (BOLA)
vuln_class: bola

## Description

A REST API exposes individual records such as orders, invoices, and saved addresses.
Authentication tells the API who is making a request.
Object-level authorization decides whether that caller may perform the requested action on the specific record.
BOLA occurs when the API skips that decision or applies it incorrectly.
In the fictional ShopAPI, a customer may be allowed to view their own orders while another customer's orders remain private.
The API must enforce access on the server for each record and action. An unpredictable record identifier does not replace that check.

## Attack pattern

1. Identify which ShopAPI operations read, update, or delete an individual order.
2. For each operation, document the policy for the order owner and for a customer with no permission to that order.
3. Review whether the server applies that policy before returning order data or changing order state. Check list responses for records outside the caller's permissions as well.

## Oracle pattern

ShopAPI returns `404 Not Found` with the generic JSON error code `ORDER_NOT_FOUND`
when an order is missing or the authenticated customer lacks permission to access
it. Both cases use the same response body. The response omits the order `id`,
`customer_email`, and `items` fields so it reveals neither the order's existence
nor its contents.

A denied write leaves the order unchanged. An authenticated owner with read
permission receives `200 OK` and the details of their own order.

## Example spec

The fictional ShopAPI fixture contains order `demo-order-001`, owned by
`customer@example.com`, and reserves `demo-order-missing` as an ID with no record.
The example checks the owner's permitted read and the generic response for a
missing order. The cross-account denial check remains pending.

```yaml
version: "1"
id: HW-bola-owner
name: "bola: an owner can read their order and gets a generic error for a missing order"
actors:
  owner: {}
steps:
  - name: Sign in as the fixture owner
    actor: owner
    request:
      method: POST
      path: /api/login
      json:
        email: customer@example.com
        password: shopapi-demo-password
    expect:
      status: 200
    capture:
      owner_token:
        json_path: $.access_token
  - name: "oracle: the owner can read their own order"
    actor: owner
    request:
      method: GET
      path: /api/orders/demo-order-001
      headers:
        Authorization: "Bearer {{ owner_token }}"
    expect:
      status: 200
      json:
        equals:
          $.id: demo-order-001
          $.customer_email: customer@example.com
  - name: "oracle: a missing order returns the generic error"
    actor: owner
    request:
      method: GET
      path: /api/orders/demo-order-missing
      headers:
        Authorization: "Bearer {{ owner_token }}"
    expect:
      status: 404
      json:
        equals:
          $.code: ORDER_NOT_FOUND
        not_exists:
          - $.id
          - $.customer_email
          - $.items
```

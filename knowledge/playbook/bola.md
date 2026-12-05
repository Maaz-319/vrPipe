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

An authenticated customer with no access to an order receives the denial response defined by ShopAPI's policy. That can be `403 Forbidden`, or `404 Not Found` if the API conceals whether the order exists.
The response contains no private order fields or customer details. If the policy conceals existence, the response should be indistinguishable from the response for a missing order.
A denied write leaves the order unchanged. An authorized owner can still perform the actions their permissions allow.

## Example spec

This example checks the owner side of the authorization policy. The fictional
ShopAPI fixture contains order `demo-order-001`, owned by `customer@example.com`.
The final check expects ShopAPI to return that order to its authenticated owner.
The separate check that ShopAPI denies access to other customers remains pending.

```yaml
version: "1"
id: HW-bola-owner
name: "bola: an order owner can read their own order"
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
```

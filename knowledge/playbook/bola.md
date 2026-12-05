# Broken Object Level Authorization (BOLA)
vuln_class: bola

## Description

A REST API exposes individual records such as orders, invoices, and saved addresses.
Authentication tells the API who is making a request.
Object-level authorization decides whether that caller may perform the requested action on the specific record.
BOLA occurs when the API skips that decision or applies it incorrectly.
In the fictional ShopAPI, a customer may create and read their own orders while another customer's orders must remain private.
The API must enforce access on the server for each record and action.
An unpredictable record identifier does not replace that check.

## Attack pattern

1. Register and sign in as two separate ShopAPI customers, a victim and an attacker.
2. As the victim, create an order and record the returned order identifier.
3. As the attacker, request the victim's order by identifier using the attacker's own sign-in token.
4. Confirm the secure outcome: the API denies access with the generic not-found response and does not return order fields.
5. Confirm the owner outcome: the victim can still read their own order.

## Oracle pattern

A secure API denies access to a record when the caller lacks permission, returns `403 Forbidden` or `404 Not Found` according to its policy, and omits the record's private fields.

ShopAPI returns `404 Not Found` with the generic JSON error code `ORDER_NOT_FOUND`
when an order is missing or the authenticated customer lacks permission to access
it. Both cases use the same response body.
The response omits the order `id`, `customer_email`, and `items` fields so it reveals neither the order's existence nor its contents.
An authenticated owner with read permission receives `200 OK` and the details of their own order.

## Example spec

This fictional ShopAPI example creates a victim-owned order, then checks that another authenticated customer cannot read it.
It also confirms the owner can read their own order.

```yaml
version: "1"
id: HW-bola
name: "bola: another customer cannot read an order they do not own"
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
  - name: Create an order as the victim
    actor: victim
    request:
      method: POST
      path: /api/orders
      headers:
        Authorization: "Bearer {{ victim_token }}"
      json:
        item_name: demo-widget
        quantity: 1
    expect:
      status: 201
    capture:
      order_id:
        json_path: $.id
  - name: Owner can read their own order
    actor: victim
    request:
      method: GET
      path: "/api/orders/{{ order_id }}"
      headers:
        Authorization: "Bearer {{ victim_token }}"
    expect:
      status: 200
      json:
        equals:
          $.id: "{{ order_id }}"
  - name: "oracle: another customer cannot read the order"
    actor: attacker
    request:
      method: GET
      path: "/api/orders/{{ order_id }}"
      headers:
        Authorization: "Bearer {{ attacker_token }}"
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

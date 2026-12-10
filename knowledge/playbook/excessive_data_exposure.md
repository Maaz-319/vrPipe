# Excessive Data Exposure
vuln_class: excessive_data_exposure

## Description

Excessive data exposure occurs when an API returns fields beyond what the caller needs or is allowed to read.
Permission to view a record does not automatically grant access to every field on it.
A response schema defines the fields intended for each endpoint and audience.
The server applies field-level access rules before creating the response.
Errors, logs, and caches also need to respect the same access policy.
Review response schemas whenever stored records gain new fields.

## Attack pattern

1. Register and sign in as a ShopAPI seller, and list a catalog item that includes internal-only fields.
2. Sign in as a regular ShopAPI customer.
3. Request the public catalog view for that item as the customer.
4. Confirm the secure outcome: the response includes only public catalog fields and omits supplier notes and internal accounting data.

## Oracle pattern

A secure public catalog response contains only fields intended for that audience.
ShopAPI returns `200 OK` for the catalog item with public fields such as `name`, `price_cents`, and `availability`.
The response omits private fields such as `supplier_notes`, `cost_cents`, and `inventory_margin`.
The same record may exist internally, but the public view does not expose those fields.

## Example spec

This fictional ShopAPI example creates an item with internal fields, then verifies the customer-facing catalog response exposes only public data.

```yaml
version: "1"
id: HW-excessive-data-exposure
name: "excessive_data_exposure: public catalog omits internal item fields"
actors:
  seller: {}
  customer: {}
steps:
  - name: Register the seller account
    actor: seller
    request:
      method: POST
      path: /api/register
      json:
        email: "seller_${RUN_ID}@example.com"
        password: shopapi-demo-password
    expect:
      status: [201, 409]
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
  - name: Sign in as the seller
    actor: seller
    request:
      method: POST
      path: /api/login
      json:
        email: "seller_${RUN_ID}@example.com"
        password: shopapi-demo-password
    expect:
      status: 200
    capture:
      seller_token:
        json_path: $.access_token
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
  - name: Create a catalog item with internal fields
    actor: seller
    request:
      method: POST
      path: /api/seller/items
      headers:
        Authorization: "Bearer {{ seller_token }}"
      json:
        name: "Demo Lamp ${RUN_ID}"
        price_cents: 2599
        availability: in_stock
        supplier_notes: "bulk supplier contract"
        cost_cents: 900
        inventory_margin: 0.65
    expect:
      status: 201
    capture:
      item_id:
        json_path: $.id
  - name: "oracle: public catalog omits internal item fields"
    actor: customer
    request:
      method: GET
      path: "/api/catalog/items/{{ item_id }}"
      headers:
        Authorization: "Bearer {{ customer_token }}"
    expect:
      status: 200
      json:
        equals:
          $.name: "Demo Lamp ${RUN_ID}"
          $.price_cents: 2599
          $.availability: in_stock
        not_exists:
          - $.supplier_notes
          - $.cost_cents
          - $.inventory_margin
```

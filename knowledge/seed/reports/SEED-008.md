# GET /users/v1 exposes admin flags and session tokens

The public user list returns more than it should. For every account it
includes whether the user is an administrator and the user's current auth
token:

```
$ curl -s http://vampi.example.test/users/v1 | jq '.users[0]'
{
  "username": "willow_ops",
  "email": "willow_ops@example.com",
  "admin": true,
  "auth_token": "eyJhbGciOiJIUzI1NiJ9.<snip>"
}
```

No authentication is needed. With the token from this list an attacker can
act as any user, including the admins the same list points out.

Expected: the list should return only usernames and emails (or nothing at
all to anonymous callers), never privilege flags or tokens.

severity: critical
reporter: ashgrove (ashgrove.reports@example.com)

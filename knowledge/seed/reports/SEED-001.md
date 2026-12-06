# SQL injection in the user lookup endpoint

Hello,

The endpoint that returns a single user by username builds its SQL query from
the path value without escaping it. A quote in the username breaks out of the
string, and an `OR` condition makes the query match a user who was never asked
for.

Steps:

1. Ask for a username that does not exist. The API correctly answers 404:

```
curl -s http://vampi.example.test/users/v1/nobody_here
```

2. Ask again with an injected condition:

```
curl -s "http://vampi.example.test/users/v1/nobody_here'%20OR%20'1'='1"
```

3. The second request returns 200 with the username and email of a different,
   real account.

Impact: anyone can pull account data out of the users table without logging in,
and the same flaw likely allows reading other columns.

Suggested fix: use a parameterized query or the ORM filter instead of string
formatting.

Regards,
lanternbyte (lanternbyte@example.com)

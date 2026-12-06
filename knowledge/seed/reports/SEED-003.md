# Username lookup ignores everything after a SQL comment

GET /users/v1/{username} is injectable. Short version:

- `GET /users/v1/alice_demo` -> 200, alice_demo's profile (expected)
- `GET /users/v1/alice_demo'--` -> 200, the same profile (not expected)
- `GET /users/v1/alice_demo'xyz` -> 500

The trailing `'--` closes the quoted string and comments out the rest of the
query, so a username that should not exist still resolves to a real user.
That means the value is pasted straight into SQL. With a UNION payload this
should give read access to the whole database, including password hashes.

Severity: high. No authentication needed.

Fix: bind the username as a query parameter.

reported by copperwren-sec (security@example.com)

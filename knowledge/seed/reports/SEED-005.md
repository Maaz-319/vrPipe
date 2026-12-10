# CVE-2026-31337: account discovery through /users/v1/login responses

Severity: Medium (my estimate)

Summary: POST /users/v1/login is an account oracle. The failure text tells the
caller whether the submitted username belongs to a real account. I wrote a
short loop over 500 candidate names and got a clean list of registered users
in under a minute, without a single valid password.

How I checked:

- registered a throwaway account `pebble_probe` (pebble_probe@example.com)
- logged in as `pebble_probe` with a wrong password: message says the
  password is wrong for that username
- logged in as `pebble_probe_zz` (not registered): message says the username
  does not exist
- repeated with other names; the pattern held every time

Why it matters: attackers can skip guessing usernames and spend their whole
password-spraying budget on accounts that exist.

Fix suggestion: return the same error string, status and response shape for
"no such user" and "wrong password".

-- r. kestrel, independent researcher (kestrel.sec@example.com)

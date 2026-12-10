# Login error messages reveal which usernames exist

Hi,

The login endpoint answers differently depending on whether the username is
registered, so anyone can check if an account exists before trying passwords.

Unknown username:

```
curl -s -X POST http://vampi.example.test/users/v1/login \
  -H 'Content-Type: application/json' \
  -d '{"username": "no_such_person_77", "password": "whatever1"}'
```

```json
{"status": "fail", "message": "Username does not exist"}
```

Known username, wrong password:

```
curl -s -X POST http://vampi.example.test/users/v1/login \
  -H 'Content-Type: application/json' \
  -d '{"username": "maple_tester", "password": "whatever1"}'
```

```json
{"status": "fail", "message": "Password is not correct for the given username."}
```

Both come back with HTTP 200, only the message changes. A script can walk a
list of common usernames and keep the ones that get the second message.

Expected: one generic message such as "Username or password incorrect" for
both cases.

Thanks,
lanternbyte (lanternbyte@example.com)

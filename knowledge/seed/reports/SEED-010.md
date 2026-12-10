# No throttling on login

POST /users/v1/login never slows down or locks out. I sent about 5k wrong
passwords for my own account `quill_runner` from one IP over ten minutes and
every response came back instantly with the normal failure message. No 429,
no captcha, no lockout email.

Please add rate limiting or account lockout.

quill_runner@example.com

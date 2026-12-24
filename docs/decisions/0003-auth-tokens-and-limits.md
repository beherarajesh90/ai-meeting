# 0003: Tokens, refresh rotation, rate limits and test database

Status: accepted for M1. Owner: backend. The Android developer should read the refresh section, because it changes what the app has to do.

## Access and refresh tokens

An access token is an HS256 JWT that lives 15 minutes and is not stored. It carries `sub` (the user id), `iat`, `exp`, a random `jti` and `token_use: access`. The backend pins the algorithm, requires all of those claims, and checks `exp` against its own clock. A valid token for an account that no longer exists gets a 401.

A refresh token is 32 random bytes, handed out once and stored only as a SHA-256 hash. It lives 30 days and works once.

## Refresh rotation, and what reuse does

Each use of a refresh token revokes it and issues the next one in the same family. A family is one sign-in on one device, so a phone and a tablet have separate families.

Refresh, replay handling and logout for one user take turns on a single lock (a `SELECT ... FOR UPDATE` on the user row), and each re-reads the token after getting it. Without that, a logout or a replay that arrives while a refresh is half done could miss the token the refresh just wrote, and leave one live. Two tests hold a refresh open to prove it.

If a token that was already used (or revoked) is presented again, the backend revokes the whole family and answers `401 unauthenticated`. The revocation is committed before the response, so the newer token dies too. Two refresh requests with the same token take turns on a row lock, so at most one succeeds.

The cost is on the Android side. If the app sends a refresh, the backend rotates, and the response is lost on a bad connection, then the retry reuses a spent token and the user is signed out. The app should keep one refresh in flight at a time, write the new token to storage before using it, and treat `401` from refresh as "sign in again". A short grace window would soften the lost-response case, but it would also let a thief replay a stolen token for that window, so it is not in v1.

Expired token rows are deleted a week after they expire, whenever the user gets new tokens, so the table does not grow without bound and a late client still hears `token_expired`.

## Rate limits

An in-memory sliding window, per backend process, checked before any password hashing. The numbers are settings with these defaults:

| Rule | Default |
|---|---|
| Login attempts per IP | 30 per minute |
| Login attempts per email | 5 per 15 minutes, counted before the password is checked and cleared by a good login. After that the email is locked for the rest of the window, even for the right password |
| Register attempts per IP | 20 per hour |
| Register attempts per email | 5 per hour |

The IP limits are loose on purpose. Behind Docker Desktop, phones on the LAN can all arrive from one address. The email lock is the tighter control, and it has a known cost: someone who knows an email can keep it locked by guessing wrong passwords. That is the usual trade for a service with no second factor, and the window is short.

The limiter uses the socket address and ignores `X-Forwarded-For`, because a caller can write that header. Behind a reverse proxy (M12), start uvicorn with `--proxy-headers` and the proxy's address in `--forwarded-allow-ips`. State is in memory, so a restart clears it and two backend processes would each count separately. A shared store would replace the class if the backend ever scales out.

The limiter holds at most 10,000 keys. When it is full it drops expired keys first, then the oldest. A flood of distinct addresses could therefore push out an active lock. Reaching that takes thousands of live keys, which is far more than one address can make, so it is a known and accepted risk for v1.

An unknown email still runs a full password check against a dummy hash, so it takes as long as a wrong password.

## Errors and logs

One error shape for everything: routes raise `AppError`, and handlers cover validation, unknown routes (`404 not_found`), wrong methods (`405 method_not_allowed`) and unexpected exceptions (`500 internal_error`, with nothing about the cause in the body). Every response has an `X-Request-ID` header and the error body repeats it.

Password hashing runs in a small dedicated pool of four threads, because each hash uses 64 MiB. A login ends its database transaction before it hashes, so a burst of logins does not hold every pooled connection. The engine hides statement parameters, so a failed query does not print its bound values into the log. The database driver's own message can still quote a value in some errors, for example a duplicate key. The code handles that one case itself and no other path is known. A display name with control characters is refused for the same reason.

Logs are one JSON line each, with the request id. Request lines carry method, path (no query string), status, duration and client address. A test checks that passwords, emails, tokens and the Authorization header never appear in a log line.

## Tests use a real PostgreSQL

The API tests run against the compose Postgres. A session fixture drops and recreates a database called `quorum_test`, runs the Alembic migration, and each test truncates the tables. A name that does not end in `_test` is refused, so the tests cannot touch the `quorum` development database. If Postgres is not reachable the tests fail with a message, they do not skip. CI runs a Postgres service for the same purpose. `TEST_DATABASE_URL` overrides the default (`127.0.0.1:5433`, user and password `quorum`).

Two checks guard the migration: upgrade, downgrade and upgrade again on a scratch database, and a comparison of the models against the migrated schema.

## Running migrations

The backend container runs `alembic upgrade head` and then starts uvicorn. That is fine for one instance. With more than one, run the migration as its own step first.

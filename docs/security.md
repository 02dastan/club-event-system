# Security plan

Risks specific to the Student-Club Event Management System and the controls in the code.

| # | Risk | Control | Where |
|---|---|---|---|
| 1 | A student edits, cancels or creates another club's event. | Every write checks the role and club ownership on the server; a denied attempt returns 403 and is written to `audit_log`. | `users/access.py`, `events/service.py`; test `test_student_cannot_create_event_and_attempt_is_audited` |
| 2 | Password guessing on the sign-in form. | Passwords stored only as PBKDF2-SHA256 hashes with salt; failed sign-ins are rate-limited per client. | `users/auth.py`, `LoginLimit` in `users/router.py` |
| 3 | Another site makes the browser send a request with the user's session cookie (CSRF). | Session cookie is HttpOnly and SameSite; write requests from a foreign `Origin` are rejected. | `users/router.py`; test `test_secure_account_session_and_cross_origin_protection` |
| 4 | Telegram bot token or mail password appears in the repository. | Secrets are read from environment variables or a `.env` file that is in `.gitignore`; only `.env.example` with empty values is committed. Error messages never include the token. | `config.py`, `.gitignore`; ADR-003 |
| 5 | A user uploads a script or HTML page disguised as an image, which is then served to other users. | Only JPEG, PNG and WebP are accepted, checked from the file's first bytes; 5 MB limit; random file names; `X-Content-Type-Options: nosniff`. Only the club organizer (or an admin for logos) can upload. | `media/storage.py`, `media/router.py`; tests in `tests/test_media.py` |
| 6 | Someone links their Telegram chat to another person's account. | One-time code, stored only as a hash, valid for 10 minutes, accepted only from a private chat; one chat per account. | `notifications/telegram.py`; test `test_telegram_codes_expire_rotate_and_cannot_be_reused` |
| 7 | Two students take the last seat at the same time (overbooking). | Registration runs in a `BEGIN IMMEDIATE` transaction; a unique constraint allows one registration per student. | `registrations/service.py`, ADR-002; test `test_concurrent_requests_cannot_overbook_the_last_seat` |

## Planned for a hosted deployment

- Run behind HTTPS (reverse proxy) so session cookies and passwords are encrypted in transit.
- Restrict the `.env` file to the service account (`chmod 600`).

# Automated testing

**Command:** `python -m pytest -v` (from the repository root, after `pip install -r requirements.txt`)

**Verified result:** `70 passed, 1 warning in 5.30s` on macOS, Python 3.13.12 and pytest 8.3.4,
using the dependencies in `requirements.txt` at commit `a0846a81dba2a6500ab43bdae5a1c32dd12c1911`.
The warning is an AnyIO deprecation warning from Starlette's test client.

## Required test types

| Type | Test | Behavior protected |
|---|---|---|
| Successful business operation | `tests/test_registrations.py::test_student_registers_and_confirmation_is_queued` | A student registers and a confirmation is queued for delivery. |
| Validation / business-rule failure | `tests/test_registrations.py::test_registration_rejected_when_event_is_full` | Nobody can register beyond capacity. |
| Edge case | `tests/test_registrations.py::test_concurrent_requests_cannot_overbook_the_last_seat` | Two simultaneous requests for the last seat: exactly one succeeds. |
| Repository / integration | `tests/test_notification_jobs.py::test_app_scheduler_delivers_due_reminder_with_no_manual_call` | Real SQLite file + running worker: a due reminder is delivered with no manual call. |
| Failure / resilience | `tests/test_notifications.py::test_registration_succeeds_while_notification_channels_are_down` | Telegram and e-mail are down, registration still succeeds and the message stays queued for retry. |
| Failure / resilience | `tests/test_registrations.py::test_registration_is_rolled_back_if_outbox_write_fails` | A failed database write leaves no partial registration. |
| Failure / resilience | `tests/test_event_created.py::test_same_event_delivered_twice_is_counted_once` | A repeated domain event does not repeat the statistic update. |
| Security | `tests/test_events.py::test_student_cannot_create_event_and_attempt_is_audited` | Unauthorized users cannot change events; attempts are audited. |
| Security | `tests/test_media.py::test_upload_rejects_wrong_type_and_large_files` | Disguised scripts and files over 5 MB are rejected. |
| Configuration | `tests/test_notification_channels.py::test_wrong_smtp_password_becomes_delivery_error_and_closes_connection` | A wrong mail password is reported, not crashed on. |

## Test files

| File | Area |
|---|---|
| `test_registrations.py` | Registration rules, capacity, cancellation, concurrency |
| `test_events.py`, `test_catalog_management.py` | Event rules, catalog search, organizer workflows |
| `test_auth.py` | Accounts, sessions, CSRF, admin approval |
| `test_notifications.py`, `test_notification_jobs.py` | Outbox, dispatcher, retries, reminders, Telegram linking |
| `test_notification_channels.py` | `.env` loading, SMTP login and encryption, bot replies, test message |
| `test_event_created.py` | Domain event and idempotent statistics consumer |
| `test_media.py` | Cover and logo upload rules and permissions |

No test needs a network connection, Telegram or a mail server: they use temporary databases and fake adapters.

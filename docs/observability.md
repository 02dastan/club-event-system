# Observability plan

How the team understands what the running system is doing.

## Logs (server console)

| Event | Example log line | Source |
|---|---|---|
| Channels at start-up | `Notifications: Telegram is ON (@sdu_club_events_bot, account linking on).` | `main.py` |
| Wrong bot token | `Telegram rejected the bot token (Unauthorized). Check TELEGRAM_BOT_TOKEN in .env. Telegram stays OFF.` | `main.py` |
| Message not delivered | `Notification 42 to user 7 was not delivered (attempt 2 of 5): SMTP: (535, Username and Password not accepted)` | `notifications/dispatcher.py` |
| Messages delivered | `Delivered 3 notification(s).` | `notifications/dispatcher.py` |
| Background job fails / recovers | `Notification job failed (Telegram linking): DeliveryError: ...` then `Notification job works again (...)` | `main.py` |
| Every HTTP request with status code | `"POST /api/events/5/registrations HTTP/1.1" 409 Conflict` | uvicorn access log |

Repeated identical job errors are logged once, so an outage does not flood the console.

## Stored records

- `audit_log` table: every denied action (user, action, target, time).
- `notification_outbox` table: every message with status `PENDING`, `SENT` or `FAILED` and the number of attempts.

## Metrics

| Metric | How to get it |
|---|---|
| Undelivered notifications (main health metric) | `SELECT COUNT(*) FROM notification_outbox WHERE status = 'FAILED'` |
| Notification backlog | `SELECT COUNT(*) FROM notification_outbox WHERE status = 'PENDING'` |
| Denied actions per hour | `SELECT strftime('%Y-%m-%d %H', created_at), COUNT(*) FROM audit_log GROUP BY 1` |
| Full events | events where registrations = capacity |

## How we notice a failure

1. **Mail or Telegram stops working:** a `WARNING ... was not delivered` line appears; `PENDING` messages grow
   and become `FAILED` after 5 attempts. The administrator checks the console or runs the backlog query and
   presses **Send test message** on the account page to confirm the fix.
2. **Wrong configuration at start-up:** the start-up lines show `Telegram is OFF` or `e-mail is OFF`.
3. **Someone probes protected actions:** the denied-actions count in `audit_log` rises.

A monitoring platform is not used; the plan above is enough for one server.

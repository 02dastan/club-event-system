# Component Diagram: Notifications module (C4 level 3)

The Notifications module delivers every message the system sends. It is the most important part to
understand when a student says "I did not get a reminder".

![Component diagram](../diagrams/component-diagram.png)

[Open full-size image](../diagrams/component-diagram.png) | [Mermaid source](../diagrams/component-diagram.mmd)

## Responsibilities

| Component | Responsibility |
|---|---|
| SqliteOutbox | Stores a message in the same transaction as the business change (transactional outbox). |
| ReminderJob | Queues one reminder per participant per event start time. |
| NotificationDispatcher | Sends pending messages through the user's channel; marks `SENT` or retries, `FAILED` after 5 attempts. |
| TelegramAdapter / SmtpAdapter | Adapter pattern: turn `send(address, text)` into the external API and its errors into `DeliveryError`. |
| TelegramLinkService / Poller | Links a Telegram chat to an account with a one-time code valid for 10 minutes. |
| Notifications router | Channel status, link and unlink Telegram, send a test message. |

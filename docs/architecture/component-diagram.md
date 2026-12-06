# Component Diagram: Notifications module (C4 level 3)

The Notifications module delivers every message the system sends. It is the most important part to
understand when a student says "I did not get a reminder".

```mermaid
flowchart LR
    subgraph BIZ["Business modules"]
        EV["EventService<br/>[events/service.py]"]
        REG["RegistrationService<br/>[registrations/service.py]"]
    end

    subgraph NOTIF["Notifications module"]
        OUTBOX["SqliteOutbox<br/>[outbox.py]<br/>enqueue() inside the caller's transaction"]
        REM["ReminderJob<br/>[reminders.py]<br/>24 h before start, once per start time"]
        DISP["NotificationDispatcher<br/>[dispatcher.py]<br/>picks the channel, retries up to 5 times"]
        PORT["NotificationSender port<br/>send(address, text)"]
        TGA["TelegramAdapter<br/>[sender.py]"]
        SMA["SmtpAdapter<br/>[sender.py]<br/>STARTTLS/SSL, login, HTML e-mail"]
        LINK["TelegramLinkService + Poller<br/>[telegram.py]<br/>one-time /start codes"]
        ROUTER["Notifications router<br/>[router.py]<br/>status, link, test message"]
    end

    CONTACTS["UserDirectory<br/>[users/contacts.py]<br/>Telegram chat id or e-mail"]
    CONFIG["config.py<br/>.env settings"]
    DB[("SQLite<br/>notification_outbox")]
    TG["Telegram Bot API"]
    SMTP["SMTP server"]

    EV -- "enqueue" --> OUTBOX
    REG -- "enqueue" --> OUTBOX
    REM -- "enqueue_reminder" --> OUTBOX
    OUTBOX --> DB
    DISP -- "pending()" --> OUTBOX
    DISP -- "contact_for(user)" --> CONTACTS
    DISP --> PORT
    PORT --> TGA
    PORT --> SMA
    TGA --> TG
    SMA --> SMTP
    LINK -- "getUpdates, reply" --> TG
    LINK -- "link_telegram" --> CONTACTS
    ROUTER --> LINK
    ROUTER -- "send_now (test)" --> DISP
    CONFIG -. "token, SMTP login" .-> TGA
    CONFIG -. "token, SMTP login" .-> SMA
```

## Responsibilities

| Component | Responsibility |
|---|---|
| SqliteOutbox | Stores a message in the same transaction as the business change (transactional outbox). |
| ReminderJob | Queues one reminder per participant per event start time. |
| NotificationDispatcher | Sends pending messages through the user's channel; marks `SENT` or retries, `FAILED` after 5 attempts. |
| TelegramAdapter / SmtpAdapter | Adapter pattern: turn `send(address, text)` into the external API and its errors into `DeliveryError`. |
| TelegramLinkService / Poller | Links a Telegram chat to an account with a one-time code valid for 10 minutes. |
| Notifications router | Channel status, link and unlink Telegram, send a test message. |

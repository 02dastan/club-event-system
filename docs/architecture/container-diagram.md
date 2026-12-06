# Container Diagram (C4 level 2)

Updated for Milestone 4 to match the implemented system.

```mermaid
flowchart TB
    S["Student<br/>[Person]"]
    O["Club organizer<br/>[Person]"]
    A["Administrator<br/>[Person]"]

    subgraph SYS["Student-Club Event Management System"]
        WEB["Web app<br/>[HTML, CSS, JavaScript modules]<br/>Catalog, sign-in and sign-up pages, clubs,<br/>registrations, organizer and admin screens."]
        API["Backend API<br/>[Python 3.10, FastAPI, modular monolith]<br/>Users, Clubs, Events, Registrations,<br/>Notifications, Media, Statistics."]
        WORKER["Notification worker<br/>[asyncio task inside the API process]<br/>Reminders, outbox dispatch every 15 s,<br/>Telegram link polling every 3 s."]
        DB[("Database<br/>[SQLite]<br/>Accounts, sessions, clubs, events,<br/>registrations, outbox, audit log,<br/>cover and logo references.")]
        FILES[("Upload folder<br/>[File system]<br/>Event covers and club logos.")]
    end

    TG["Telegram Bot API<br/>[External system]"]
    SMTP["SMTP mail server<br/>[External system, e.g. Gmail]"]

    S -- "uses in browser" --> WEB
    O -- "uses in browser" --> WEB
    A -- "uses in browser" --> WEB
    WEB -- "REST API, session cookie<br/>[HTTP / JSON]" --> API
    API -- "SQL in transactions" --> DB
    API -- "saves and serves images" --> FILES
    WORKER -- "reads outbox, marks sent" --> DB
    WORKER -- "sendMessage, getUpdates<br/>[HTTPS]" --> TG
    WORKER -- "sends e-mail<br/>[SMTP + STARTTLS/SSL]" --> SMTP
    TG -- "messages in the bot chat" --> S
    SMTP -- "e-mail" --> S
```

**Legend.** Boxes inside the frame are containers of our system. Boxes outside are people and external systems.

## Notes

- FastAPI serves the web app as static files. The browser shows state and submits actions; the API enforces
  role, ownership, registration and capacity rules.
- The worker runs in the same process as the API. It starts only in normal mode; demo mode prints messages
  to the console instead of sending them (see [ADR-001](../adr/ADR-001-notification-outbox.md) and
  [ADR-003](../adr/ADR-003-notification-channel-configuration.md)).
- Uploaded images are stored on disk next to the database; the database stores only the file name
  (see [ADR-004](../adr/ADR-004-media-module-and-file-storage.md)).

# Deployment Diagram

The system runs as one Python process on one computer (local deployment, Option B in Milestone 4).

```mermaid
flowchart TB
    USER["User<br/>[Student, organizer, administrator]"]

    subgraph CLIENT["User device"]
        BROWSER["Web browser<br/>Web app: index.html, app.js, style.css"]
    end

    subgraph HOST["Server computer (Windows, Linux or macOS)"]
        subgraph PROC["Python 3.10 process: uvicorn"]
            API["FastAPI application<br/>app.main:create_app"]
            WORKER["Notification worker<br/>(asyncio task)"]
        end
        ENV[".env file<br/>secrets, not in git"]
        DB[("club_events.db<br/>SQLite file")]
        UP[("club_events_uploads/<br/>covers and logos")]
    end

    TG["Telegram Bot API<br/>api.telegram.org"]
    SMTP["SMTP server<br/>smtp.gmail.com:587"]

    USER --> BROWSER
    BROWSER -- "HTTP :8000<br/>(HTTPS behind a proxy when hosted)" --> API
    API --> DB
    API --> UP
    WORKER --> DB
    ENV -. "read at start-up" .-> API
    WORKER -- "HTTPS" --> TG
    WORKER -- "SMTP + STARTTLS" --> SMTP
```

| Node | What runs there |
|---|---|
| User device | Any modern browser. No installation. |
| Server computer | `uvicorn app.main:create_app --factory --app-dir src`, the SQLite file, the upload folder and `.env`. |
| Telegram Bot API | External. Used only when `TELEGRAM_BOT_TOKEN` is set. |
| SMTP server | External. Used only when `SMTP_HOST` is set. |

Setup steps are in [docs/deployment.md](../deployment.md).

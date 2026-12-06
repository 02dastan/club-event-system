# Deployment Diagram

The system runs as one Python process on one computer (local deployment, Option B in Milestone 4).

![Deployment diagram](../diagrams/deployment-diagram.png)

[Open full-size image](../diagrams/deployment-diagram.png) | [Mermaid source](../diagrams/deployment-diagram.mmd)

| Node | What runs there |
|---|---|
| User device | Any modern browser. No installation. |
| Server computer | `uvicorn app.main:create_app --factory --app-dir src`, the SQLite file, the upload folder and `.env`. |
| Telegram Bot API | External. Used only when `TELEGRAM_BOT_TOKEN` is set. |
| SMTP server | External. Used only when `SMTP_HOST` is set. |

Setup steps are in [docs/deployment.md](../deployment.md).

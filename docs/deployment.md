# Deployment (reproducible local deployment)

## Required software

- Python 3.10 or newer
- Git
- A web browser

## 1. Get the code and install

```bash
git clone https://github.com/02dastan/club-event-system.git
cd club-event-system
python -m venv .venv
```

Activate the environment:

- Windows PowerShell: `.venv\Scripts\Activate.ps1`
- macOS / Linux: `source .venv/bin/activate`

```bash
python -m pip install -r requirements.txt
```

There is no build step: the web app is plain HTML, CSS and JavaScript served by FastAPI.

## 2. Configure (optional)

```bash
cp .env.example .env        # Windows: Copy-Item .env.example .env
```

| Variable | Needed for | Default |
|---|---|---|
| `CLUB_EVENTS_ADMIN_EMAIL`, `CLUB_EVENTS_ADMIN_PASSWORD` | Creating the first administrator on an empty database | none |
| `TELEGRAM_BOT_TOKEN` | Telegram notifications | off |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD` | E-mail notifications | off |
| `CLUB_EVENTS_DB` | Database file | `club_events.db` |
| `CLUB_EVENTS_UPLOADS` | Folder for covers and logos | `club_events_uploads/` |
| `CLUB_EVENTS_DEMO` | `1` starts demo mode with sample users | off |

Never commit `.env`. How to get a bot token and a Gmail app password: [notifications-setup.md](notifications-setup.md).

## 3. Database setup

Nothing to do. SQLite creates `club_events.db` and all tables on the first start. To start clean, stop the
server and delete `club_events.db` and `club_events_uploads/`.

## 4. Test

```bash
python -m pytest -v
```

Expected result: all tests pass (70 at Milestone 4). Tests use temporary databases and fake Telegram and SMTP.

## 5. Start

For real accounts, create the initial administrator by setting both variables before the first start.
On macOS/Linux, for example:

```bash
export CLUB_EVENTS_ADMIN_EMAIL=admin@example.com
printf 'Initial administrator password: '
IFS= read -rs CLUB_EVENTS_ADMIN_PASSWORD
printf '\n'
export CLUB_EVENTS_ADMIN_PASSWORD
```

Use a unique password of at least 12 characters. These variables bootstrap an administrator only if one
does not already exist; do not commit the password. PowerShell users can set these variables in their
session before starting. The notification settings are optional for the core application.

```bash
uvicorn app.main:create_app --factory --app-dir src
```

Open <http://127.0.0.1:8000>. The console shows which notification channels are on.

Demo mode with sample users and no real messages:

```bash
CLUB_EVENTS_DEMO=1 uvicorn app.main:create_app --factory --app-dir src
```

PowerShell: `$env:CLUB_EVENTS_DEMO = '1'` first, then the `uvicorn` command. Remove it with
`Remove-Item Env:CLUB_EVENTS_DEMO`.

See the [Deployment diagram](architecture/deployment-diagram.md).

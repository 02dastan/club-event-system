# Student-Club Event Management System

A single place for SDU students to discover, join and organize student-club events.
Course project for CSS 217 Software Architecture and Design Patterns (SDU).

## Problem

Student clubs at SDU struggle with event promotion and coordination because announcements
are fragmented across Instagram, Telegram and WhatsApp. Students miss events because of
information overload, while club leaders lack a reliable way to manage registrations.

## Team

| Student ID | Name |
|---|---|
| 190107049 | Adilet Kaskatayev |
| 240107105 | Bakdaulet Karzhaubay |
| 240107050 | Dastan Tolkynov |
| 240107104 | Atabek Bakhytzhanov |

## What the app supports

- **Students** search and filter events, join clubs, register for events, and cancel their own registrations.
- **Organizers** publish, edit, and cancel their club's events and manage club members and event participants.
- **Administrators** review organizer requests, assign roles, manage clubs, and control self-service sign-up.
- **Notifications** cover registration confirmations, event reminders, event changes, cancellations, and new
  events from clubs a student has joined.

**Stack** · Python 3.10+, FastAPI, SQLite, HTML, JavaScript, and pytest.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows PowerShell, use `python -m venv .venv` and `.venv\Scripts\Activate.ps1`.

### Demo for the milestone presentation

```bash
CLUB_EVENTS_DEMO=1 uvicorn app.main:create_app --factory --app-dir src
```

On PowerShell, set `$env:CLUB_EVENTS_DEMO = '1'` and run the `uvicorn` command separately.
Open [the app](http://127.0.0.1:8000). The demo uses `club_events_demo.db` and starts with sample users and the SDU Robotics Club.

1. Choose **Club Organizer** and publish an event with a future start time.
2. Switch to **Student One**, find the event using the catalog, and register. A repeat attempt shows the duplicate rule.
3. Open the notification outbox and choose **Send pending notifications**. The status changes to `SENT` and the simulated message goes to the server console.
4. Open **My registrations** to cancel the booking, then switch back to the organizer to edit or cancel the event.

### Run with real accounts

```bash
export CLUB_EVENTS_ADMIN_EMAIL=admin@example.com
printf 'Initial administrator password: '
IFS= read -rs CLUB_EVENTS_ADMIN_PASSWORD
printf '\n'
export CLUB_EVENTS_ADMIN_PASSWORD
uvicorn app.main:create_app --factory --app-dir src
```

Use a unique administrator password of at least 12 characters. The two administrator variables create
the first administrator when the database has no administrator account. The normal app uses account
sessions for identity. If your shell still has demo mode enabled, run `unset CLUB_EVENTS_DEMO` on
macOS/Linux or `Remove-Item Env:CLUB_EVENTS_DEMO` in PowerShell before starting this mode.

1. Sign up as a student and submit an organizer request from the account screen.
2. Sign in as the administrator, approve the request, then create a club and select the approved organizer.
3. Sign in as that organizer to publish the club's first event. Other students can browse the catalog and join.

The default database is `club_events.db`. Set `CLUB_EVENTS_DB` to use a different SQLite file in either mode.
The [API reference](http://127.0.0.1:8000/docs) lists the endpoints. Use HTTPS for a hosted installation.

### Telegram and e-mail delivery

Copy `.env.example` to `.env` and fill in the channels you want, then restart the server. `.env` is in
`.gitignore`. [docs/notifications-setup.md](docs/notifications-setup.md) explains how to create the bot and a
Gmail app password.

| Variable | Purpose |
|---|---|
| `TELEGRAM_BOT_TOKEN` | Token from @BotFather. The server reads the bot username from it. |
| `TELEGRAM_BOT_USERNAME` | Optional bot username, without `@`. |
| `SMTP_HOST`, `SMTP_PORT` | Mail server, for example `smtp.gmail.com` and `587`. The default port is `587`. |
| `SMTP_USERNAME`, `SMTP_PASSWORD` | Mailbox that sends the e-mails. Gmail needs an app password. |
| `SMTP_SECURITY` | `starttls`, `ssl` or `none`. Chosen from the port when empty (465 is SSL, 25 is none). |
| `SMTP_FROM`, `SMTP_FROM_NAME` | Sender address and name. The address defaults to `SMTP_USERNAME`. |
| `NOTIFICATION_INTERVAL_SECONDS` | How often pending messages are sent. The default is 15. |
| `TELEGRAM_POLL_SECONDS` | How often Telegram linking is checked. The default is 3. |

At start-up the console shows which channels are on. A user who linked Telegram gets messages in the bot
chat; everyone else gets e-mail. To link Telegram, press **Link Telegram** on the account page, open the
link within 10 minutes and press **Start**; the bot confirms in the chat. **Send test message** on the
account page sends a message to your own channel right away. Run one application worker for the
notification dispatcher.

### Images

Organizers add a cover image when they create or edit an event, and administrators or club organizers add a
club logo in the club editor. JPG, PNG and WebP files up to 5 MB are accepted; the server checks the file
contents, not only the name. Uploaded files are stored next to the database, in `club_events_uploads/`
(ignored by git), or in the folder set by `CLUB_EVENTS_UPLOADS`.

An event with no cover shows a photo for its category (workshop, talk, competition, hackathon, meetup,
sports, music, arts, or a general one). A club with no logo shows its first letter. These photos and the home
page banner are openly licensed (CC BY 2.0 and CC0); authors and links are in
[src/app/static/img/CREDITS.md](src/app/static/img/CREDITS.md) and under **Photo credits** at the bottom of
the page.

### Run the tests

```bash
python -m pytest -v
```

The tests use in-memory or temporary SQLite databases and substitute the notification transports.

## Code structure

```
src/app/
  main.py            composition root and notification worker lifecycle
  database.py        SQLite connections, write transactions, and demo data
  users/             accounts, sessions, access, audit log, and user contacts
  clubs/             clubs, memberships, and organizer rosters
  events/            event catalog and organizer workflows
  registrations/     registration, cancellation, capacity, and participant lists
  notifications/     outbox, reminders, Telegram linking, and transport adapters
  static/            responsive web app served by FastAPI
tests/               automated tests
```

The business modules generally use router, service and repository layers. The composition root wires
shared database access, callbacks between services, and an in-process event bus.

## Architecture documents

- [Architecture overview, changes since Milestone 3, team contributions](docs/architecture.md)
- [Container diagram](docs/architecture/container-diagram.md)
- [Component diagram (Notifications)](docs/architecture/component-diagram.md)
- [Deployment diagram](docs/architecture/deployment-diagram.md)
- [Context diagram](docs/architecture/context-diagram.md)
- [Selected architecture](docs/architecture/selected-architecture.md)
- [Class diagram of the implemented flow](docs/architecture/class-diagram.md)
- ADRs: [ADR-001 notification outbox](docs/adr/ADR-001-notification-outbox.md),
  [ADR-002 one registration per student](docs/adr/ADR-002-one-registration-per-student.md),
  [ADR-003 notification channel configuration](docs/adr/ADR-003-notification-channel-configuration.md),
  [ADR-004 Media module and file storage](docs/adr/ADR-004-media-module-and-file-storage.md)
- [Deployment instructions](docs/deployment.md)
- [Testing](docs/testing.md)
- [Security plan](docs/security.md)
- [Observability plan](docs/observability.md)

## Technologies

Python 3.10+, FastAPI, Uvicorn, SQLite, plain HTML/CSS/JavaScript modules, pytest, httpx (test client),
Telegram Bot API and SMTP for notifications.

## Known limitations

- SQLite and one server process: fine for one university, but it does not scale to several servers.
- Each user gets a notification through one channel only (Telegram if linked, otherwise e-mail).
- No waiting list: when an event is full, students cannot queue for a freed seat (planned next).
- Pages have no own URLs (single-page app), so a page such as sign-up cannot be bookmarked.
- Real Telegram and e-mail delivery need the team's bot token and mailbox in `.env`.

## Repository structure

- `docs/requirements.md` - functional requirements and constraints
- `docs/stakeholders.md` - problem, scope, stakeholders and needs
- `docs/quality-attributes.md` - measurable quality scenarios
- `docs/architecture/` - diagrams and selected architecture
- `docs/adr/` - architecture decision records
- `src/` - source code
- `tests/` - automated tests

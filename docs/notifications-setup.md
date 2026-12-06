# Setting up Telegram and e-mail notifications

The code for both channels is complete. To turn a channel on, create a `.env` file with its
credentials and restart the server. The `.env` file is in `.gitignore`, so the token and the
password stay on your computer.

```powershell
cd D:\path\to\club-event-system
Copy-Item .env.example .env
notepad .env
```

## Who gets what, and when

| When | Who | Message |
|---|---|---|
| An organizer publishes an event | members of the hosting club | `New club event: ...` |
| A student registers | that student | `You are registered for ...` |
| An organizer edits an event | registered students | `Event updated: ...` |
| An organizer cancels an event | registered students | `Event cancelled: ...` |
| An organizer removes a participant | that student | `Your registration ... was cancelled ...` |
| 24 hours before the start | registered students | `Reminder: ...` |

Each user gets every message through one channel: Telegram when they linked it on the account
page, otherwise e-mail to their account address. Messages are first saved in the outbox
(ADR-001). A background worker sends pending messages every 15 seconds and retries a failed
message up to 5 times.

## Telegram

1. In Telegram, open **@BotFather** and send `/newbot`.
2. Enter a display name, for example `SDU Club Events`, then a username that ends in `bot`,
   for example `sdu_club_events_bot`.
3. BotFather replies with a token such as `1234567890:AAH...`. Put it in `.env`:
   ```
   TELEGRAM_BOT_TOKEN=1234567890:AAH...
   ```
   `TELEGRAM_BOT_USERNAME` is optional: the server reads the username from the token.

A bot can write to a person only after that person opens the bot and presses **Start**. The
account page handles this. **Link Telegram** gives a one-time link that works for 10 minutes;
the student opens it and presses Start. The bot confirms in the chat, and the account page
shows that Telegram is linked a few seconds later. **Switch to email** unlinks Telegram.

Each student gets their own private chat with the bot; nobody sees other people's messages.

## E-mail (Gmail)

The server signs in to one mailbox for the project and sends each student a separate e-mail.

1. Create a Gmail account for the project, or use an existing one.
2. Turn on 2-Step Verification: Google Account > Security.
3. Open <https://myaccount.google.com/apppasswords>, create an app password named
   `SDU Club Events` and copy the 16 letters.
4. Put them in `.env`:
   ```
   SMTP_HOST=smtp.gmail.com
   SMTP_PORT=587
   SMTP_USERNAME=your.project@gmail.com
   SMTP_PASSWORD=abcd efgh ijkl mnop
   ```
   The spaces in a Gmail app password are optional. Your normal Gmail password does not work.

Other providers use the same fields:

| Provider | `SMTP_HOST` | `SMTP_PORT` | Password |
|---|---|---|---|
| Gmail | `smtp.gmail.com` | `587` | App password |
| Mail.ru | `smtp.mail.ru` | `465` | Password for external apps |
| Yandex | `smtp.yandex.ru` | `465` | App password |

A personal Gmail account can send about 500 e-mails a day. University Microsoft 365 or Google
Workspace accounts often have SMTP sign-in turned off, so a separate mailbox is easier.

## Start and check

```powershell
.venv\Scripts\Activate.ps1
uvicorn app.main:create_app --factory --app-dir src
```

The console shows which channels are on:

```
INFO:     Notifications: Telegram is ON (@sdu_club_events_bot, account linking on).
INFO:     Notifications: e-mail is ON (smtp.gmail.com:587 (STARTTLS, login your.project@gmail.com), from your.project@gmail.com).
```

Then sign in, open **Account** and press **Send test message**. It goes to your own channel
right away. If it does not arrive, the console shows the reason.

| Console message | Fix |
|---|---|
| `Telegram rejected the bot token: Unauthorized` | Copy the token from BotFather again. |
| `SMTP: (535, ... Username and Password not accepted ...)` | Use an app password, not the account password. |
| `Telegram: Forbidden: bot was blocked by the user` | The student must unblock the bot or switch to e-mail. |
| `No email channel is configured for user N` | `SMTP_HOST` is empty in `.env`. |

E-mails from a new address can land in the spam folder at first.

Demo mode (`CLUB_EVENTS_DEMO=1`) never sends real messages: it prints them in the console.

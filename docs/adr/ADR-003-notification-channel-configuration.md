# ADR-003: Configure real notification channels through a .env file

**Status:** Accepted (Milestone 4)

## Context

After Milestone 3 the notification code existed, but it was not connected: without environment variables the
dispatcher did not start and messages stayed `PENDING`. The SMTP adapter connected without encryption or login,
so Gmail, Outlook and Mail.ru refused it. The lecturer asked us to connect Telegram and e-mail. Secrets (bot
token, mail password) must not appear in the repository.

## Decision

- Read settings from environment variables, with an optional `.env` file loaded at start-up (`src/app/config.py`).
  `.env` is in `.gitignore`; `.env.example` lists every variable with empty values.
- SMTP uses STARTTLS on port 587 or SSL on port 465 and signs in with `SMTP_USERNAME` / `SMTP_PASSWORD`.
- Telegram needs only `TELEGRAM_BOT_TOKEN`; the bot username is read with `getMe`. A wrong token switches
  Telegram off with an error in the log.
- A "Send test message" endpoint sends straight to the user's channel so a configuration can be checked at once.

## Reasons

- Secrets stay out of git (security requirement of Milestone 4).
- One file to fill in makes deployment reproducible for every team member.
- Encryption and login are required by every public mail provider.

## Alternative considered

- **Hard-coded settings in the code:** rejected, because secrets would be committed.
- **`python-dotenv` package:** works, but adds a dependency for 30 lines of code; our loader also never
  overrides variables already set in the shell.

## Consequences

- Positive: the team turns on a channel by editing `.env` only; the console shows which channels are on.
- Negative: secrets are stored in a plain file on the server, so the server account must be protected.
- Each user still gets each message through one channel only (Telegram if linked, otherwise e-mail).

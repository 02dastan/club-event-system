# ADR-004: Separate Media module, images stored as files

**Status:** Accepted (Milestone 4)

## Context

The lecturer asked for images to make the pages attractive. Organizers need a cover for each event and clubs
need a logo. Uploaded files are untrusted input: a script renamed to `.jpg` must not be served to other users.

## Decision

- Add a new **Media** module (`src/app/media/`) with its own tables `event_covers` and `club_logos`.
  Events and Clubs are not changed; Media asks them only whether the event or club exists.
- Store the image bytes in an upload folder next to the database (`club_events_uploads/`); the database keeps
  only a random file name.
- Accept only JPEG, PNG and WebP up to 5 MB. The type is read from the first bytes of the file, not from its name.
- The browser sends the file as the raw request body, so no multipart package is needed.
- Events without a cover show an openly licensed photo for their category.

## Reasons

- Follows our modular monolith rule: each module owns its tables and talks to others through services.
- Files on disk keep the SQLite database small and let the web server cache images.
- Checking file contents blocks disguised scripts and HTML.

## Alternative considered

- **Store images as BLOBs in SQLite:** simpler backup, but the database grows quickly and every image request
  goes through Python.
- **Add `cover_url` columns to `events` and `clubs`:** fewer tables, but it would mix image handling into the
  Events and Clubs modules and needs a schema migration for existing databases.

## Consequences

- Positive: covers and logos are optional and independent of event logic; permission rules reuse `AccessPolicy`.
- Negative: backups must include the upload folder as well as the database file.
- A hosted deployment needs a persistent disk for the upload folder.

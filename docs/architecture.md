# Architecture (Milestone 4)

**Style:** modular monolith. One FastAPI process with modules Users, Clubs, Events, Registrations,
Notifications, Media and Statistics. Business modules have router, service and repository layers where
applicable and own their tables. The composition root also wires cross-module
callbacks, a shared database and an in-process event bus. Messages leave the system through the Notifications
module (transactional outbox, ADR-001).

## Diagrams

- [Context diagram](architecture/context-diagram.md)
- [Container diagram](architecture/container-diagram.md) (updated for Milestone 4)
- [Component diagram: Notifications module](architecture/component-diagram.md)
- [Deployment diagram](architecture/deployment-diagram.md)
- [Class diagram of the registration flow](architecture/class-diagram.md)
- [Selected architecture](architecture/selected-architecture.md)

## Decisions

- [ADR-001: Notification outbox](adr/ADR-001-notification-outbox.md)
- [ADR-002: One registration per student](adr/ADR-002-one-registration-per-student.md)
- [ADR-003: Configure real notification channels through a .env file](adr/ADR-003-notification-channel-configuration.md) (new)
- [ADR-004: Separate Media module, images stored as files](adr/ADR-004-media-module-and-file-storage.md) (new)

## Main changes since Milestone 3

| What changed | Why | Influenced by |
|---|---|---|
| Real accounts with sessions, sign-up, separate sign-in and sign-up pages, admin approval of organizers. Demo user switcher kept only for demo mode. | Milestone 3 used a header to choose the user, which anyone could fake. | Security quality attribute; requirement that only organizers publish events. |
| Telegram and e-mail are really connected: `.env` configuration, SMTP with STARTTLS and login, bot token check, Telegram linking with bot replies, test message. | Messages stayed `PENDING`; Gmail refused unencrypted SMTP. | Lecturer feedback; implementation problem (ADR-003). |
| New notification worker inside the API process runs reminders and dispatch every 15 s; failures are logged with the reason. | Milestone 3 dispatched only on a manual button. | Reliability; requirement FR5 (reminders). |
| Domain event `EventCreated` on an in-process event bus; Statistics module counts events per club, idempotently. | Decouple statistics from event creation. | Modifiability; repeated-event failure case. |
| New Media module for event covers and club logos; category photos and a banner. | Pages needed images. | Lecturer feedback (ADR-004); security of uploads. |
| Static files are revalidated on every load. | Browsers kept old CSS and JavaScript after an update. | Implementation problem found in testing. |

## Team contributions

| Member | Contribution | Repository evidence |
|---|---|---|
| Dastan Tolkynov (240107050) | Milestone 3 prototype and tests; `EventCreated` domain event and club statistics; Telegram and e-mail connection (`.env`, SMTP login, bot replies, test message); Media module with covers, logos and photos; Milestone 4 documentation. | [a8998b3](https://github.com/02dastan/club-event-system/commit/a8998b3), [3d0ec97](https://github.com/02dastan/club-event-system/commit/3d0ec97), [a7a78bd](https://github.com/02dastan/club-event-system/commit/a7a78bd) |
| Bakdaulet Karzhaubay (240107105) | Accounts and sessions, sign-up, admin page, club management, event edit and cancel, reminders, Telegram linking; event catalog search and mobile layout. | [eeb93f8](https://github.com/02dastan/club-event-system/commit/eeb93f8), [e2ce6b0](https://github.com/02dastan/club-event-system/commit/e2ce6b0) |
| Atabek Bakhytzhanov (240107104) | Separate sign-in and sign-up pages, editor dialogs, confirmations for destructive actions; denied-access counter; Milestone 1-2 materials; Milestone 4 diagram images. | [da988c6](https://github.com/02dastan/club-event-system/commit/da988c6), [62979b4](https://github.com/02dastan/club-event-system/commit/62979b4), [7d7b52c](https://github.com/02dastan/club-event-system/commit/7d7b52c) |

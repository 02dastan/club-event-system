# Container Diagram (C4 level 2)

Updated for Milestone 4 to match the implemented system.

![Container diagram](../diagrams/container-diagram.png)

[Open full-size image](../diagrams/container-diagram.png) | [Mermaid source](../diagrams/container-diagram.mmd)

**Legend.** Boxes inside the frame are containers of our system. Boxes outside are people and external systems.

## Notes

- FastAPI serves the web app as static files. The browser shows state and submits actions; the API enforces
  role, ownership, registration and capacity rules.
- The worker runs in the same process as the API. It starts only in normal mode; demo mode prints messages
  to the console instead of sending them (see [ADR-001](../adr/ADR-001-notification-outbox.md) and
  [ADR-003](../adr/ADR-003-notification-channel-configuration.md)).
- Uploaded images are stored on disk next to the database; the database stores only the file name
  (see [ADR-004](../adr/ADR-004-media-module-and-file-storage.md)).

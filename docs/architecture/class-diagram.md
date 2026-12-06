# Class diagram: "create and register for an event"

![Class diagram](../diagrams/class-diagram.png)

[Open full-size image](../diagrams/class-diagram.png) | [Mermaid source](../diagrams/class-diagram.mmd)

`app/main.py` (composition root) creates all objects and decides which adapters the dispatcher receives.
Tests replace the adapters with `FakeNotificationSender`.

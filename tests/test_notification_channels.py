"""Telegram and e-mail wiring: .env settings, SMTP login, bot replies and the test message.

No real Telegram or SMTP server is used.
"""
import io
import json
import smtplib
import urllib.error

import pytest
from fastapi import FastAPI, Header, HTTPException
from fastapi.testclient import TestClient

from app.config import load_env_file, smtp_settings, telegram_settings
from app.database import connect
from app.main import create_app, default_senders
from app.notifications import sender as sender_module
from app.notifications.dispatcher import NotificationDispatcher
from app.notifications.outbox import NOTIFICATION_SCHEMA, SqliteOutbox
from app.notifications.router import make_router
from app.notifications.sender import (DeliveryError, HttpTelegramBotApi, SmtpAdapter, TelegramTokenRejected,
                                      email_subject, plain_text, smtp_connection_factory)
from app.notifications.telegram import (HELP, LINK_FAILED, LINKED, SqliteTelegramLinks,
                                        TelegramLinkPoller, TelegramLinkService)
from app.users.contacts import UserDirectory
from conftest import FakeNotificationSender


# --- .env file and settings ---

def test_env_file_fills_missing_variables_only(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("# comment\n\nSMTP_HOST=smtp.gmail.com\nexport SMTP_PORT = 587\n"
                   "SMTP_FROM_NAME=\"SDU Club Events\"\nTELEGRAM_BOT_TOKEN=from-file\n", encoding="utf-8")
    for name in ("SMTP_HOST", "SMTP_PORT", "SMTP_FROM_NAME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "from-shell")

    loaded = load_env_file(env)

    assert sorted(loaded) == ["SMTP_FROM_NAME", "SMTP_HOST", "SMTP_PORT"]
    import os
    assert (os.environ["SMTP_PORT"], os.environ["SMTP_FROM_NAME"]) == ("587", "SDU Club Events")
    assert os.environ["TELEGRAM_BOT_TOKEN"] == "from-shell"  # the shell wins


def test_env_file_rejects_a_broken_line(tmp_path):
    env = tmp_path / ".env"
    env.write_text("SMTP_HOST smtp.gmail.com\n", encoding="utf-8")
    with pytest.raises(ValueError, match="line 1"):
        load_env_file(env)


def test_missing_env_file_is_fine(tmp_path):
    assert load_env_file(tmp_path / "missing.env") == []


def test_smtp_settings_pick_encryption_from_port_and_clean_gmail_app_password():
    gmail = smtp_settings({"SMTP_HOST": "smtp.gmail.com", "SMTP_USERNAME": "club@gmail.com",
                           "SMTP_PASSWORD": "abcd efgh ijkl mnop"})
    assert (gmail.port, gmail.security, gmail.password) == (587, "starttls", "abcdefghijklmnop")
    assert (gmail.from_address, gmail.from_name) == ("club@gmail.com", "SDU Club Events")

    assert smtp_settings({"SMTP_HOST": "smtp.mail.ru", "SMTP_PORT": "465"}).security == "ssl"
    assert smtp_settings({"SMTP_HOST": "relay.local", "SMTP_PORT": "25"}).security == "none"
    assert smtp_settings({}) is None
    assert smtp_settings({"SMTP_HOST": "  "}) is None


@pytest.mark.parametrize("env, message", [
    ({"SMTP_HOST": "h", "SMTP_PORT": "abc"}, "SMTP_PORT"),
    ({"SMTP_HOST": "h", "SMTP_SECURITY": "tls13"}, "SMTP_SECURITY"),
    ({"SMTP_HOST": "h", "SMTP_USERNAME": "u"}, "SMTP_PASSWORD"),
    ({"SMTP_HOST": "h", "SMTP_PASSWORD": "p"}, "SMTP_USERNAME"),
])
def test_smtp_settings_explain_mistakes(env, message):
    with pytest.raises(ValueError, match=message):
        smtp_settings(env)


def test_telegram_settings_need_only_the_token():
    assert telegram_settings({}) is None
    settings = telegram_settings({"TELEGRAM_BOT_TOKEN": "123:abc", "TELEGRAM_BOT_USERNAME": "@SDUEventsBot"})
    assert (settings.token, settings.username) == ("123:abc", "SDUEventsBot")
    assert telegram_settings({"TELEGRAM_BOT_TOKEN": "123:abc"}).username is None


# --- SMTP connection: encryption and login ---

class RecordingSmtp:
    instances = []

    def __init__(self, host, port, timeout=None, context=None):
        self.calls = [("connect", host, port)]
        self.closed = False
        RecordingSmtp.instances.append(self)

    def starttls(self, context=None):
        self.calls.append(("starttls",))

    def login(self, user, password):
        if password == "wrong":
            raise smtplib.SMTPAuthenticationError(535, b"Username and Password not accepted")
        self.calls.append(("login", user, password))

    def send_message(self, msg):
        self.calls.append(("send", msg["To"]))

    def close(self):
        self.closed = True

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


@pytest.fixture
def fake_smtplib(monkeypatch):
    RecordingSmtp.instances = []
    monkeypatch.setattr(sender_module.smtplib, "SMTP", RecordingSmtp)
    monkeypatch.setattr(sender_module.smtplib, "SMTP_SSL", RecordingSmtp)
    return RecordingSmtp


def test_smtp_adapter_uses_starttls_and_login(fake_smtplib):
    settings = smtp_settings({"SMTP_HOST": "smtp.gmail.com", "SMTP_USERNAME": "club@gmail.com",
                              "SMTP_PASSWORD": "app-password"})
    adapter = SmtpAdapter(smtp_connection_factory(settings), settings.from_address, settings.from_name)

    adapter.send("student@example.com", "Reminder: 'Arduino workshop' starts on 25.11.2026 12:00 at B112.")

    smtp = fake_smtplib.instances[0]
    assert smtp.calls == [("connect", "smtp.gmail.com", 587), ("starttls",),
                          ("login", "club@gmail.com", "app-password"), ("send", "student@example.com")]
    assert smtp.closed


def test_smtp_ssl_port_skips_starttls(fake_smtplib):
    settings = smtp_settings({"SMTP_HOST": "smtp.mail.ru", "SMTP_PORT": "465",
                              "SMTP_USERNAME": "club@mail.ru", "SMTP_PASSWORD": "secret"})
    with smtp_connection_factory(settings)() as smtp:
        pass
    assert smtp.calls == [("connect", "smtp.mail.ru", 465), ("login", "club@mail.ru", "secret")]


def test_wrong_smtp_password_becomes_delivery_error_and_closes_connection(fake_smtplib):
    settings = smtp_settings({"SMTP_HOST": "smtp.gmail.com", "SMTP_USERNAME": "club@gmail.com",
                              "SMTP_PASSWORD": "wrong"})
    adapter = SmtpAdapter(smtp_connection_factory(settings), settings.from_address)
    with pytest.raises(DeliveryError, match="not accepted"):
        adapter.send("student@example.com", "Hello")
    assert fake_smtplib.instances[0].closed


def test_email_has_readable_subject_sender_name_and_both_bodies():
    smtp_messages = []

    class Smtp:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def send_message(self, msg):
            smtp_messages.append(msg)

    SmtpAdapter(Smtp, "club@gmail.com", "SDU Club Events").send(
        "student@example.com", "New club event: 'Robots <3' on 14.12.2026 18:00 at Room A101.")
    msg = smtp_messages[0]

    assert msg["Subject"] == "New club event: 'Robots <3'"
    assert msg["From"] == "SDU Club Events <club@gmail.com>"
    assert msg["Date"] and msg["Message-ID"]
    assert plain_text(msg).startswith("New club event: 'Robots <3' on 14.12.2026 18:00 at Room A101.")
    assert "Robots &lt;3" in msg.get_body(("html",)).get_content()


@pytest.mark.parametrize("text, subject", [
    ("Reminder: 'Arduino workshop' starts on 25.11.2026 12:00 at B112.", "Reminder: 'Arduino workshop'"),
    ("You are registered for 'Chess night' on 01.12.2026 19:00 at Hall.", "You are registered for 'Chess night'"),
    ("Your registration for 'Chess night' was cancelled by the organizer.",
     "Your registration for 'Chess night' was cancelled by the organizer"),
])
def test_email_subject(text, subject):
    assert email_subject(text) == subject


# --- Telegram HTTP client ---

def test_telegram_error_description_is_kept_and_token_is_not_leaked(monkeypatch):
    def blocked(request, timeout):
        body = io.BytesIO(json.dumps({"ok": False, "error_code": 403,
                                      "description": "Forbidden: bot was blocked by the user"}).encode())
        raise urllib.error.HTTPError(request.full_url, 403, "Forbidden", {}, body)

    monkeypatch.setattr(sender_module.urllib.request, "urlopen", blocked)
    result = HttpTelegramBotApi("123:SECRET").send_message(5, "hi")
    assert result == {"ok": False, "description": "Forbidden: bot was blocked by the user"}

    def offline(request, timeout):
        raise urllib.error.URLError(f"cannot reach {request.full_url}")

    monkeypatch.setattr(sender_module.urllib.request, "urlopen", offline)
    with pytest.raises(DeliveryError) as error:
        HttpTelegramBotApi("123:SECRET").get_me()
    assert "SECRET" not in str(error.value)


# --- Telegram bot answers in the chat ---

@pytest.fixture
def db():
    connection = connect(":memory:")
    connection.executescript(NOTIFICATION_SCHEMA)
    yield connection
    connection.close()


class FakeBot:
    def __init__(self, updates):
        self.updates = updates
        self.replies = []

    def get_updates(self, offset=None):
        updates, self.updates = self.updates, []
        return updates

    def send_message(self, chat_id, text):
        self.replies.append((chat_id, text))
        return {"ok": True}


def _message(update_id, chat_id, text, chat_type="private"):
    return {"update_id": update_id, "message": {"chat": {"type": chat_type, "id": chat_id}, "text": text}}


def test_bot_confirms_link_and_explains_a_bad_link(db):
    contacts = UserDirectory(db)
    links = TelegramLinkService(SqliteTelegramLinks(db), contacts, lambda: db, "SDUEventsBot")
    code = links.issue_link(3).rsplit("=", 1)[1]
    bot = FakeBot([
        _message(1, 5001, f"/start {code}"),
        _message(2, 5002, "/start " + "x" * 32),
        _message(3, 5003, "hello"),
        _message(4, -100, "/start", chat_type="group"),
    ])

    assert TelegramLinkPoller(bot, links).poll() == 1

    assert bot.replies == [(5001, LINKED), (5002, LINK_FAILED), (5003, HELP)]
    assert contacts.contact_for(3).address == "5001"


def test_failed_reply_does_not_stop_linking(db):
    contacts = UserDirectory(db)
    links = TelegramLinkService(SqliteTelegramLinks(db), contacts, lambda: db, "SDUEventsBot")
    code = links.issue_link(3).rsplit("=", 1)[1]

    class BrokenReplies(FakeBot):
        def send_message(self, chat_id, text):
            raise DeliveryError("Telegram sendMessage request failed.")

    assert TelegramLinkPoller(BrokenReplies([_message(1, 5001, f"/start {code}")]), links).poll() == 1
    assert contacts.contact_for(3).channel == "telegram"


# --- "Send test message" button and channel status ---

def _notifications_client(db, senders):
    contacts = UserDirectory(db)
    outbox = SqliteOutbox(db)
    app = FastAPI()
    clock = [100.0]

    def current_user_id(test_user: str = Header(default="")):
        if not test_user:
            raise HTTPException(401)
        return int(test_user)

    app.include_router(make_router(outbox, NotificationDispatcher(outbox, contacts, senders),
                                   current_user_id=current_user_id, demo_mode=False,
                                   contacts=contacts, clock=lambda: clock[0]))
    return TestClient(app), clock


def test_test_message_goes_to_the_users_channel_with_a_cooldown(db):
    senders = {"telegram": FakeNotificationSender(), "email": FakeNotificationSender()}
    client, clock = _notifications_client(db, senders)

    assert client.post("/api/notifications/test").status_code == 401
    assert client.post("/api/notifications/test", headers={"Test-User": "2"}).json() == {"channel": "telegram"}
    assert client.post("/api/notifications/test", headers={"Test-User": "3"}).json() == {"channel": "email"}
    assert [address for address, _ in senders["telegram"].sent] == ["100200300"]
    assert [address for address, _ in senders["email"].sent] == ["student2@example.com"]

    assert client.post("/api/notifications/test", headers={"Test-User": "3"}).status_code == 429
    clock[0] += 21
    assert client.post("/api/notifications/test", headers={"Test-User": "3"}).status_code == 200


def test_test_message_reports_missing_or_failing_channel(db):
    client, _ = _notifications_client(db, {"email": FakeNotificationSender(fail=True)})

    off = client.post("/api/notifications/test", headers={"Test-User": "2"})
    assert (off.status_code, off.json()["detail"]) == (503, "Telegram delivery is not configured on this server.")

    failed = client.post("/api/notifications/test", headers={"Test-User": "3"})
    assert failed.status_code == 502
    assert "channel is down" not in failed.text  # the reason stays in the server log


def test_status_shows_which_channels_work(db):
    client, _ = _notifications_client(db, {"email": FakeNotificationSender()})
    assert client.get("/api/notifications/telegram", headers={"Test-User": "3"}).json() == {
        "enabled": False, "linked": False, "channel": "email", "channel_ready": True,
        "email_enabled": True, "telegram_enabled": False,
    }
    assert client.get("/api/notifications/telegram", headers={"Test-User": "2"}).json()["channel_ready"] is False


# --- composition root ---

def test_real_mode_turns_on_only_configured_channels():
    assert default_senders() == {}
    settings = smtp_settings({"SMTP_HOST": "smtp.gmail.com", "SMTP_USERNAME": "c@gmail.com",
                              "SMTP_PASSWORD": "p"})
    assert set(default_senders(smtp=settings)) == {"email"}
    assert set(default_senders(smtp=settings, telegram_api=HttpTelegramBotApi("1:a"))) == {"email", "telegram"}
    assert set(default_senders(demo_mode=True)) == {"email", "telegram"}


def test_app_finds_bot_username_from_token(tmp_path, monkeypatch):
    for name in ("SMTP_HOST", "TELEGRAM_BOT_USERNAME", "CLUB_EVENTS_ADMIN_EMAIL", "CLUB_EVENTS_ADMIN_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    monkeypatch.setattr(HttpTelegramBotApi, "get_me", lambda self: {"username": "SDUEventsBot"})

    app = create_app(str(tmp_path / "events.db"), demo_mode=False, scheduler_interval=0)
    with TestClient(app):
        assert set(app.state.dispatcher.channels) == {"telegram"}
        assert any(route.path == "/api/notifications/telegram/link" for route in app.routes)


def test_wrong_bot_token_turns_telegram_off(tmp_path, monkeypatch):
    for name in ("SMTP_HOST", "TELEGRAM_BOT_USERNAME", "CLUB_EVENTS_ADMIN_EMAIL", "CLUB_EVENTS_ADMIN_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:wrong")

    def rejected(self):
        raise TelegramTokenRejected("Telegram rejected the bot token (Unauthorized).")

    monkeypatch.setattr(HttpTelegramBotApi, "get_me", rejected)
    app = create_app(str(tmp_path / "events.db"), demo_mode=False, scheduler_interval=0)
    with TestClient(app):
        assert app.state.dispatcher.channels == frozenset()


def test_unreachable_telegram_keeps_the_bot_on(tmp_path, monkeypatch):
    for name in ("SMTP_HOST", "CLUB_EVENTS_ADMIN_EMAIL", "CLUB_EVENTS_ADMIN_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    monkeypatch.setenv("TELEGRAM_BOT_USERNAME", "SDUEventsBot")

    def offline(self):
        raise DeliveryError("Telegram getMe request failed.")

    monkeypatch.setattr(HttpTelegramBotApi, "get_me", offline)
    app = create_app(str(tmp_path / "events.db"), demo_mode=False, scheduler_interval=0)
    with TestClient(app):
        assert app.state.dispatcher.channels == frozenset({"telegram"})


def test_test_message_subject_is_short():
    from app.notifications.router import TEST_MESSAGE
    assert email_subject(TEST_MESSAGE) == "Test message from SDU Club Events"

"""Notifications module: the NotificationSender port and its adapters (Adapter pattern).

Our code needs one simple operation: send(address, text).
Telegram and SMTP offer different, incompatible interfaces:
  - Telegram Bot API: send_message(chat_id: int, text) -> {"ok": bool, "description": ...}
  - SMTP (smtplib):   send_message(EmailMessage) with From/To/Subject headers, raises on error
Each adapter translates our call into the external interface and turns its
failure style into one DeliveryError. The dispatcher only knows NotificationSender.
"""
import html
import json
import logging
import re
import smtplib
import ssl
import urllib.error
import urllib.request
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from typing import Callable, Optional, Protocol

from ..config import SmtpSettings

log = logging.getLogger("notifications")


class DeliveryError(Exception):
    """The external channel could not deliver the message."""


class TelegramTokenRejected(DeliveryError):
    """Telegram answered that the bot token is wrong (not a network problem)."""


class NotificationSender(Protocol):
    """Port: what the Notifications module needs from any channel."""

    def send(self, address: str, text: str) -> None: ...


# ---------- Telegram ----------

class TelegramBotApi(Protocol):
    """Shape of the Telegram Bot API client (adaptee)."""

    def send_message(self, chat_id: int, text: str) -> dict: ...


class TelegramAdapter:
    """Adapter: NotificationSender -> Telegram Bot API."""

    def __init__(self, api: TelegramBotApi):
        self._api = api

    def send(self, address: str, text: str) -> None:
        try:
            result = self._api.send_message(chat_id=int(address), text=text)
        except Exception as e:  # network error, timeout, invalid chat id
            raise DeliveryError(f"Telegram: {e}") from e
        if not result.get("ok", False):
            raise DeliveryError(f"Telegram: {result.get('description', 'unknown error')}")


class HttpTelegramBotApi:
    """Real client for https://api.telegram.org (used only when a bot token is configured)."""

    def __init__(self, token: str, timeout: float = 5.0):
        self._url = f"https://api.telegram.org/bot{token}"
        self._timeout = timeout

    def send_message(self, chat_id: int, text: str) -> dict:
        return self._post("sendMessage", {"chat_id": chat_id, "text": text})

    def get_me(self) -> dict:
        """Check the token and return the bot profile, for example {"username": "SDUEventsBot"}."""
        result = self._post("getMe", {})
        if not result.get("ok") or not isinstance(result.get("result"), dict):
            raise TelegramTokenRejected(
                f"Telegram rejected the bot token ({result.get('description', 'unknown error')}).")
        return result["result"]

    def get_updates(self, offset: Optional[int] = None) -> list[dict]:
        payload = {"allowed_updates": ["message"], "timeout": 0}
        if offset is not None:
            payload["offset"] = offset
        result = self._post("getUpdates", payload)
        if not result.get("ok") or not isinstance(result.get("result"), list):
            raise DeliveryError(f"Telegram refused the update request: {result.get('description', 'unknown error')}")
        return result["result"]

    def _post(self, method: str, payload: dict) -> dict:
        body = json.dumps(payload).encode()
        req = urllib.request.Request(f"{self._url}/{method}", data=body,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                result = json.load(resp)
        except urllib.error.HTTPError as error:
            # Telegram answers 4xx with a JSON body such as
            # {"ok": false, "description": "Forbidden: bot was blocked by the user"}.
            result = _telegram_error_body(error)
            if result is None:
                raise DeliveryError(f"Telegram {method} request failed (HTTP {error.code}).") from None
        except (ValueError, OSError):
            # The underlying exception can contain the bot token in its URL.
            raise DeliveryError(f"Telegram {method} request failed.") from None
        if not isinstance(result, dict):
            raise DeliveryError(f"Telegram {method} returned an invalid response.")
        return result


def _telegram_error_body(error: urllib.error.HTTPError) -> Optional[dict]:
    try:
        result = json.loads(error.read())
    except (ValueError, OSError):
        return None
    if not isinstance(result, dict) or not isinstance(result.get("description"), str):
        return None
    return {"ok": False, "description": result["description"]}


class ConsoleTelegramBotApi:
    """Development stand-in: prints instead of calling Telegram."""

    def send_message(self, chat_id: int, text: str) -> dict:
        log.info("[telegram -> %s] %s", chat_id, text)
        return {"ok": True}


# ---------- E-mail ----------

def smtp_connection_factory(settings: SmtpSettings) -> Callable[[], smtplib.SMTP]:
    """Return a function that opens an encrypted, signed-in SMTP connection.

    Port 587 uses STARTTLS and port 465 uses SSL (Gmail, Outlook, Mail.ru and Yandex
    all accept one of these). The result is used as a context manager, which closes it.
    """
    def connect() -> smtplib.SMTP:
        context = ssl.create_default_context()
        if settings.security == "ssl":
            smtp = smtplib.SMTP_SSL(settings.host, settings.port, timeout=settings.timeout,
                                    context=context)
        else:
            smtp = smtplib.SMTP(settings.host, settings.port, timeout=settings.timeout)
        try:
            if settings.security == "starttls":
                smtp.starttls(context=context)
            if settings.username:
                smtp.login(settings.username, settings.password)
        except BaseException:
            smtp.close()
            raise
        return smtp

    return connect


_EVENT_TIME = re.compile(r"\s+(?:starts\s+)?on\s+\d{2}\.\d{2}\.\d{4}.*$", re.DOTALL)

FOOTER = ("You get this e-mail because you have an SDU Club Events account. "
          "To get notifications in Telegram instead, link Telegram on your account page.")


def email_subject(text: str) -> str:
    """'Reminder: 'Robotics' starts on 25.11.2026 12:00 at B112.' -> "Reminder: 'Robotics'"."""
    subject = _EVENT_TIME.sub("", " ".join(text.split())).split(". ", 1)[0].rstrip(".")
    if len(subject) > 120:
        subject = subject[:117].rsplit(" ", 1)[0] + "..."
    return subject or "SDU Club Events"


def _html_body(text: str) -> str:
    paragraphs = "".join(
        f'<p style="margin:0 0 12px">{html.escape(line)}</p>' for line in text.splitlines() if line.strip()
    )
    return f"""<!doctype html>
<html><body style="margin:0;padding:24px;background:#f3f6f8;font-family:'Segoe UI',Arial,sans-serif;color:#182938">
<div style="max-width:560px;margin:0 auto;background:#ffffff;border:1px solid #d7e0e6;border-radius:14px;overflow:hidden">
<div style="background:#142b3b;color:#ffffff;padding:18px 24px;font-size:20px;font-weight:700">SDU Club Events</div>
<div style="padding:24px 24px 12px;font-size:16px;line-height:1.5">{paragraphs}</div>
<div style="padding:14px 24px;border-top:1px solid #d7e0e6;font-size:13px;line-height:1.4;color:#4c5e6c">{html.escape(FOOTER)}</div>
</div></body></html>"""


def build_email(from_address: str, to_address: str, text: str,
                from_name: Optional[str] = None) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = formataddr((from_name, from_address)) if from_name else from_address
    msg["To"] = to_address
    msg["Subject"] = email_subject(text)
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=from_address.rpartition("@")[2] or None)
    msg.set_content(f"{text}\n\n--\nSDU Club Events\n{FOOTER}\n")
    msg.add_alternative(_html_body(text), subtype="html")
    return msg


def plain_text(msg: EmailMessage) -> str:
    body = msg.get_body(("plain",))
    return body.get_content() if body is not None else ""


class SmtpAdapter:
    """Adapter: NotificationSender -> SMTP server."""

    def __init__(self, smtp_factory: Callable[[], smtplib.SMTP], from_address: str,
                 from_name: Optional[str] = None):
        self._smtp_factory = smtp_factory
        self._from = from_address
        self._from_name = from_name

    def send(self, address: str, text: str) -> None:
        msg = build_email(self._from, address, text, self._from_name)
        try:
            with self._smtp_factory() as smtp:
                smtp.send_message(msg)
        except Exception as e:  # smtplib.SMTPException, OSError
            raise DeliveryError(f"SMTP: {e}") from e


class ConsoleSmtp:
    """Development stand-in for smtplib.SMTP: prints the e-mail."""

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def send_message(self, msg: EmailMessage) -> None:
        log.info("[email -> %s] %s", msg["To"], plain_text(msg).split("\n--\n")[0].strip())

"""HTTP layer for notification preferences and the prototype outbox panel."""
import time
from threading import Lock
from typing import Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Response

from ..users.contacts import UserDirectory
from .dispatcher import ChannelUnavailable, NotificationDispatcher
from .outbox import SqliteOutbox
from .sender import DeliveryError
from .telegram import TelegramLinkService

CHANNEL_NAMES = {"telegram": "Telegram", "email": "e-mail"}
TEST_MESSAGE = ("Test message from SDU Club Events. "
                "If you can read this, your notifications are working.")
TEST_COOLDOWN_SECONDS = 20


def make_router(outbox: SqliteOutbox, dispatcher: NotificationDispatcher, *,
                current_user_id: Optional[Callable[..., int]] = None, demo_mode: bool = True,
                telegram_links: Optional[TelegramLinkService] = None,
                contacts: Optional[UserDirectory] = None,
                clock: Callable[[], float] = time.monotonic) -> APIRouter:
    router = APIRouter(prefix="/api/notifications", tags=["notifications"])

    if demo_mode:
        @router.get("")
        def list_outbox():
            return outbox.list_all()

        @router.post("/dispatch")
        def dispatch():
            return dispatcher.dispatch_pending()

    if current_user_id is not None:
        last_test: dict[int, float] = {}
        test_lock = Lock()

        @router.get("/telegram")
        def telegram_status(user_id: int = Depends(current_user_id)):
            contact = contacts.contact_for(user_id) if contacts else None
            channel = contact.channel if contact else None
            return {"enabled": telegram_links is not None,
                    "linked": channel == "telegram",
                    "channel": channel,
                    "channel_ready": channel in dispatcher.channels,
                    "email_enabled": "email" in dispatcher.channels,
                    "telegram_enabled": "telegram" in dispatcher.channels}

        @router.post("/telegram/link")
        def issue_telegram_link(response: Response, user_id: int = Depends(current_user_id)):
            if telegram_links is None:
                raise HTTPException(503, "Telegram linking is not configured.")
            response.headers["Cache-Control"] = "no-store"
            return {"url": telegram_links.issue_link(user_id), "expires_in": telegram_links.EXPIRES_IN}

        @router.delete("/telegram/link", status_code=204)
        def unlink_telegram(user_id: int = Depends(current_user_id)):
            if telegram_links is None:
                raise HTTPException(503, "Telegram linking is not configured.")
            telegram_links.unlink(user_id)
            return Response(status_code=204)

        @router.post("/test")
        def send_test_message(user_id: int = Depends(current_user_id)):
            now = clock()
            with test_lock:
                if now - last_test.get(user_id, float("-inf")) < TEST_COOLDOWN_SECONDS:
                    raise HTTPException(429, f"Wait {TEST_COOLDOWN_SECONDS} seconds before the next test message.")
                last_test[user_id] = now
            try:
                channel = dispatcher.send_now(user_id, TEST_MESSAGE)
            except ChannelUnavailable as error:
                name = CHANNEL_NAMES.get(error.channel, error.channel)
                raise HTTPException(503, f"{name.capitalize()} delivery is not configured on this server.") from None
            except DeliveryError:
                # The reason (for example a wrong SMTP password) is in the server log, not in the reply.
                raise HTTPException(502, "The message could not be delivered. "
                                         "The server console shows the reason.") from None
            return {"channel": channel}

    return router

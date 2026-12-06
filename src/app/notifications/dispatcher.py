"""Notifications module: sends pending outbox messages through the right adapter."""
import logging
from dataclasses import dataclass
from threading import Lock

from ..users.contacts import UserDirectory
from .outbox import SqliteOutbox
from .sender import DeliveryError, NotificationSender

log = logging.getLogger("notifications")


@dataclass
class DispatchResult:
    sent: int = 0
    failed_attempts: int = 0


class ChannelUnavailable(Exception):
    """The user's channel is not configured on this server."""

    def __init__(self, channel: str):
        super().__init__(channel)
        self.channel = channel


class NotificationDispatcher:
    MAX_ATTEMPTS = 5

    def __init__(self, outbox: SqliteOutbox, contacts: UserDirectory,
                 senders: dict[str, NotificationSender]):
        # senders maps a channel name ("telegram", "email") to an adapter.
        # The composition root chooses the adapters; this class depends only on the port.
        self._outbox = outbox
        self._contacts = contacts
        self._senders = senders
        self._lock = Lock()

    @property
    def channels(self) -> frozenset[str]:
        """Channel names that can deliver messages on this server."""
        return frozenset(self._senders)

    def dispatch_pending(self, batch_size: int = 20) -> DispatchResult:
        result = DispatchResult()
        with self._lock:
            for message in self._outbox.pending(batch_size):
                contact = self._contacts.contact_for(message.recipient_id)
                sender = self._senders.get(contact.channel) if contact else None
                try:
                    if sender is None:
                        channel = contact.channel if contact else "none"
                        raise DeliveryError(f"No {channel} channel is configured for user {message.recipient_id}")
                    sender.send(contact.address, message.text)
                except DeliveryError as error:
                    self._outbox.mark_attempt_failed(message.id, self.MAX_ATTEMPTS)
                    result.failed_attempts += 1
                    log.warning("Notification %s to user %s was not delivered (attempt %s of %s): %s",
                                message.id, message.recipient_id, message.attempts + 1,
                                self.MAX_ATTEMPTS, error)
                else:
                    self._outbox.mark_sent(message.id)
                    result.sent += 1
        if result.sent:
            log.info("Delivered %s notification(s).", result.sent)
        return result

    def send_now(self, user_id: int, text: str) -> str:
        """Send one message straight to the user's channel, bypassing the outbox.

        Used by the "Send test message" button. Returns the channel name, raises
        ChannelUnavailable when that channel is off and DeliveryError when it fails.
        """
        contact = self._contacts.contact_for(user_id)
        if contact is None:
            raise ChannelUnavailable("none")
        sender = self._senders.get(contact.channel)
        if sender is None:
            raise ChannelUnavailable(contact.channel)
        try:
            sender.send(contact.address, text)
        except DeliveryError as error:
            log.warning("Test message to user %s through %s failed: %s", user_id, contact.channel, error)
            raise
        log.info("Test message to user %s was delivered through %s.", user_id, contact.channel)
        return contact.channel

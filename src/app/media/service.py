"""Media module: event cover images and club logos.

The module owns its own tables and files. It asks the Events and Clubs modules only
whether the event or club exists, and the access policy who may change it:
- an event cover: the organizer of the hosting club (the same rule as editing the event);
- a club logo: an administrator or the club's organizer.
"""
from typing import Any, Callable, ContextManager

from ..users.access import AccessPolicy
from .storage import ImageStore

MEDIA_SCHEMA = """
CREATE TABLE IF NOT EXISTS event_covers (
    event_id INTEGER PRIMARY KEY REFERENCES events (id) ON DELETE CASCADE,
    file     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS club_logos (
    club_id INTEGER PRIMARY KEY REFERENCES clubs (id) ON DELETE CASCADE,
    file    TEXT NOT NULL
);
"""

MEDIA_URL = "/media"


class MediaService:
    def __init__(self, db, access: AccessPolicy, store: ImageStore, *,
                 get_event: Callable[[int], Any], get_club: Callable[[int], Any],
                 transaction: Callable[[], ContextManager]):
        self._db = db
        self._access = access
        self._store = store
        self._get_event = get_event
        self._get_club = get_club
        self._transaction = transaction

    # ---------- event covers ----------

    def set_event_cover(self, user_id: int, event_id: int, data: bytes) -> str:
        self._require_event_organizer(user_id, event_id, "change event cover")
        return self._replace("event_covers", "event_id", event_id, data)

    def remove_event_cover(self, user_id: int, event_id: int) -> None:
        self._require_event_organizer(user_id, event_id, "remove event cover")
        self._remove("event_covers", "event_id", event_id)

    # ---------- club logos ----------

    def set_club_logo(self, user_id: int, club_id: int, data: bytes) -> str:
        self._require_club_manager(user_id, club_id, "change club logo")
        return self._replace("club_logos", "club_id", club_id, data)

    def remove_club_logo(self, user_id: int, club_id: int) -> None:
        self._require_club_manager(user_id, club_id, "remove club logo")
        self._remove("club_logos", "club_id", club_id)

    # ---------- reading ----------

    def urls(self) -> dict[str, dict[int, str]]:
        events = self._db.execute("SELECT event_id, file FROM event_covers").fetchall()
        clubs = self._db.execute("SELECT club_id, file FROM club_logos").fetchall()
        return {
            "events": {row["event_id"]: f"{MEDIA_URL}/{row['file']}" for row in events},
            "clubs": {row["club_id"]: f"{MEDIA_URL}/{row['file']}" for row in clubs},
        }

    # ---------- helpers ----------

    def _require_event_organizer(self, user_id: int, event_id: int, action: str) -> None:
        event = self._get_event(event_id)  # raises "not found" for a missing event
        if not self._access.is_club_organizer(user_id, event.club_id):
            raise self._access.deny(user_id, action, str(event_id))

    def _require_club_manager(self, user_id: int, club_id: int, action: str) -> None:
        self._get_club(club_id)
        if self._access.role_of(user_id) != "admin" and not self._access.is_club_organizer(user_id, club_id):
            raise self._access.deny(user_id, action, str(club_id))

    def _replace(self, table: str, key: str, owner_id: int, data: bytes) -> str:
        name = self._store.save(data)
        try:
            with self._transaction() as conn:
                old = conn.execute(f"SELECT file FROM {table} WHERE {key} = ?", (owner_id,)).fetchone()
                conn.execute(
                    f"INSERT INTO {table} ({key}, file) VALUES (?, ?)"
                    f" ON CONFLICT ({key}) DO UPDATE SET file = excluded.file",
                    (owner_id, name),
                )
        except BaseException:
            self._store.delete(name)
            raise
        if old is not None:
            self._store.delete(old["file"])
        return f"{MEDIA_URL}/{name}"

    def _remove(self, table: str, key: str, owner_id: int) -> None:
        with self._transaction() as conn:
            old = conn.execute(f"SELECT file FROM {table} WHERE {key} = ?", (owner_id,)).fetchone()
            conn.execute(f"DELETE FROM {table} WHERE {key} = ?", (owner_id,))
        if old is not None:
            self._store.delete(old["file"])

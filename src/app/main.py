"""Compose the FastAPI app and start the notification dispatcher."""
import asyncio
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import SmtpSettings, load_env_file, seconds, smtp_settings, telegram_settings
from .clubs.repository import CLUBS_SCHEMA, SqliteClubRepository
from .clubs.router import make_router as clubs_router
from .clubs.service import ClubService
from .database import Database
from .events.repository import EVENTS_SCHEMA, SqliteEventRepository
from .events.router import make_router as events_router
from .events.domain_events import EventCreated
from .events.service import EventService
from .messaging.event_bus import EventBus
from .notifications.dispatcher import NotificationDispatcher
from .notifications.outbox import NOTIFICATION_SCHEMA, SqliteOutbox
from .notifications.reminders import ReminderJob
from .notifications.router import make_router as notifications_router
from .notifications.sender import (ConsoleSmtp, ConsoleTelegramBotApi, DeliveryError,
                                   HttpTelegramBotApi, NotificationSender, SmtpAdapter,
                                   TelegramAdapter, TelegramTokenRejected,
                                   smtp_connection_factory)
from .notifications.telegram import SqliteTelegramLinks, TelegramLinkPoller, TelegramLinkService
from .registrations.repository import SqliteRegistrationRepository
from .registrations.router import make_router as registrations_router
from .registrations.service import RegistrationService
from .statistics.club_stats import ClubStatisticsConsumer
from .users.access import AccessPolicy
from .users.auth import AUTH_SCHEMA, AuthService
from .users.contacts import UserDirectory
from .users.router import make_auth_router, make_current_user
from .media.router import MediaFiles, make_router as media_router
from .media.service import MEDIA_SCHEMA, MEDIA_URL, MediaService
from .media.storage import ImageStore

STATIC = Path(__file__).parent / "static"
logger = logging.getLogger(__name__)


def default_senders(*, demo_mode: bool = False,
                    telegram_api: Optional[HttpTelegramBotApi] = None,
                    smtp: Optional[SmtpSettings] = None) -> dict[str, NotificationSender]:
    if demo_mode:
        return {
            "telegram": TelegramAdapter(ConsoleTelegramBotApi()),
            "email": SmtpAdapter(ConsoleSmtp, os.getenv("SMTP_FROM", "events@sdu.edu.kz")),
        }

    result = {}
    if telegram_api is not None:
        result["telegram"] = TelegramAdapter(telegram_api)
    if smtp is not None:
        result["email"] = SmtpAdapter(smtp_connection_factory(smtp), smtp.from_address, smtp.from_name)
    return result


def _configure_logging() -> None:
    """Show our INFO messages in the uvicorn console (uvicorn only configures its own loggers)."""
    for name in ("app", "notifications"):
        log = logging.getLogger(name)
        if not log.handlers:
            handler = logging.StreamHandler()
            handler.setFormatter(logging.Formatter("%(levelname)s:     %(message)s"))
            log.addHandler(handler)
        if log.level == logging.NOTSET:
            log.setLevel(logging.INFO)


def _bot_username(api: HttpTelegramBotApi, configured: Optional[str]) -> Optional[str]:
    """Check the token with getMe and return the bot's real username.

    Raises TelegramTokenRejected for a wrong token. A network problem only logs a warning,
    so the bot still works once Telegram can be reached.
    """
    try:
        username = api.get_me().get("username")
    except TelegramTokenRejected as error:
        logger.error("%s Check TELEGRAM_BOT_TOKEN in .env. Telegram stays OFF.", error)
        raise
    except DeliveryError as error:
        logger.warning("Could not reach Telegram to check the bot token: %s", error)
        return configured
    if configured and username and configured.lower() != username.lower():
        logger.warning("Telegram: TELEGRAM_BOT_USERNAME is @%s, but the token belongs to @%s; using @%s.",
                       configured, username, username)
    return username or configured


def _log_channels(demo_mode: bool, senders: dict, telegram_username: Optional[str],
                  smtp: Optional[SmtpSettings], linking: bool) -> None:
    if demo_mode:
        logger.info("Notifications: demo mode - messages are printed in this console, not sent.")
        return
    if "telegram" in senders:
        bot = f"@{telegram_username}" if telegram_username else "unknown bot"
        linking_state = "on" if linking else "OFF (bot username unknown)"
        logger.info("Notifications: Telegram is ON (%s, account linking %s).", bot, linking_state)
    else:
        logger.info("Notifications: Telegram is OFF - set TELEGRAM_BOT_TOKEN in .env to turn it on.")
    if "email" in senders and smtp is not None:
        logger.info("Notifications: e-mail is ON (%s).", smtp.describe())
    elif "email" in senders:
        logger.info("Notifications: e-mail is ON.")
    else:
        logger.info("Notifications: e-mail is OFF - set SMTP_HOST, SMTP_USERNAME and SMTP_PASSWORD "
                    "in .env to turn it on.")


class FreshStaticFiles(StaticFiles):
    """Make browsers re-check CSS/JS/images on every page load (a quick 304 when unchanged).

    Without this, a browser keeps using an old style.css or app.js after an update.
    """

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


def _uploads_dir(db_path, configured) -> Path:
    """Uploaded images live next to their database: club_events.db -> club_events_uploads/."""
    if configured is not None:
        return Path(configured)
    if os.getenv("CLUB_EVENTS_UPLOADS"):
        return Path(os.environ["CLUB_EVENTS_UPLOADS"])
    if str(db_path) == ":memory:":
        import tempfile
        return Path(tempfile.mkdtemp(prefix="club_events_uploads_"))
    path = Path(db_path)
    return path.with_name(f"{path.stem}_uploads")


async def run_notification_jobs(stop: asyncio.Event, interval: float, jobs) -> None:
    last_errors: dict[str, str] = {}
    while not stop.is_set():
        for name, job in jobs:
            if stop.is_set():
                return
            try:
                await asyncio.to_thread(job)
            except Exception as error:
                reason = f"{type(error).__name__}: {error}"
                if last_errors.get(name) != reason:  # do not repeat the same error every few seconds
                    logger.error("Notification job failed (%s): %s", name, reason)
                last_errors[name] = reason
            else:
                if last_errors.pop(name, None) is not None:
                    logger.info("Notification job works again (%s).", name)
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
        except asyncio.TimeoutError:
            pass


def create_app(db_path: str | None = None,
               senders: dict[str, NotificationSender] | None = None,
               clock: Callable[[], datetime] = datetime.now,
               *, demo_mode: bool | None = None,
               scheduler_interval: float | None = None,
               uploads_dir: str | Path | None = None) -> FastAPI:
    if db_path is None:
        # The server was started by uvicorn (tests always pass a database): read .env first.
        load_env_file()
    _configure_logging()
    if demo_mode is None:
        demo_mode = os.getenv("CLUB_EVENTS_DEMO") == "1"
    if scheduler_interval is None:
        scheduler_interval = seconds(os.environ, "NOTIFICATION_INTERVAL_SECONDS", 15)
    telegram_poll_interval = seconds(os.environ, "TELEGRAM_POLL_SECONDS", 3)
    smtp = None if demo_mode else smtp_settings()
    telegram = None if demo_mode else telegram_settings()
    if db_path is None:
        default_path = "club_events_demo.db" if demo_mode else "club_events.db"
        db_path = os.getenv("CLUB_EVENTS_DB", default_path)

    db = Database(db_path, demo_mode=demo_mode,
                  extra_schema=(AUTH_SCHEMA, CLUBS_SCHEMA, EVENTS_SCHEMA, NOTIFICATION_SCHEMA,
                                MEDIA_SCHEMA))
    auth = AuthService(db, transaction=db.transaction)
    if demo_mode and auth.has_real_accounts():
        db.close()
        raise ValueError("Use a separate database for demo mode")
    if not demo_mode:
        admin_email = os.getenv("CLUB_EVENTS_ADMIN_EMAIL")
        admin_password = os.getenv("CLUB_EVENTS_ADMIN_PASSWORD")
        if admin_email or admin_password:
            try:
                if not admin_email or not admin_password:
                    raise ValueError("Set both CLUB_EVENTS_ADMIN_EMAIL and CLUB_EVENTS_ADMIN_PASSWORD")
                auth.bootstrap_admin(admin_email, admin_password)
            except BaseException:
                db.close()
                raise

    current_user = make_current_user(auth, demo_mode)
    access = AccessPolicy(db)
    contacts = UserDirectory(db)
    outbox = SqliteOutbox(db)

    event_bus = EventBus()
    club_stats = ClubStatisticsConsumer(db)
    event_bus.subscribe(EventCreated, club_stats.handle)

    clubs = ClubService(SqliteClubRepository(db), access, transaction=db.transaction)
    events = EventService(
        SqliteEventRepository(db), access, clock,
        transaction=db.transaction, member_ids=clubs.member_ids,
        participant_ids=lambda event_id: registrations.participant_ids(event_id),
        enqueue=outbox.enqueue, publisher=event_bus,
    )
    registrations = RegistrationService(
        SqliteRegistrationRepository(db), events, access, outbox,
        transaction=db.transaction, clock=clock,
    )
    images = ImageStore(_uploads_dir(db_path, uploads_dir))
    media = MediaService(db, access, images, get_event=events.get_event, get_club=clubs.get_club,
                         transaction=db.transaction)

    telegram_api = HttpTelegramBotApi(telegram.token) if telegram else None
    telegram_username = None
    if telegram_api is not None:
        try:
            telegram_username = _bot_username(telegram_api, telegram.username)
        except TelegramTokenRejected:
            telegram_api = None
    enabled_senders = senders if senders is not None else default_senders(
        demo_mode=demo_mode, telegram_api=telegram_api, smtp=smtp)
    dispatcher = NotificationDispatcher(outbox, contacts, enabled_senders)
    reminders = ReminderJob(outbox, events.upcoming_published, registrations.participant_ids,
                            db.transaction, clock=clock)
    jobs = [("reminders", reminders.enqueue_due)]
    if enabled_senders:
        jobs.append(("dispatcher", dispatcher.dispatch_pending))

    telegram_links = None
    telegram_jobs = []
    if telegram_api is not None and telegram_username:
        try:
            telegram_links = TelegramLinkService(
                SqliteTelegramLinks(db), contacts, db.transaction, telegram_username,
            )
        except ValueError as error:
            logger.error("Telegram account linking is off: %s", error)
        else:
            poller = TelegramLinkPoller(telegram_api, telegram_links)
            telegram_jobs.append(("Telegram linking", poller.poll))
    _log_channels(demo_mode, enabled_senders, telegram_username, smtp, telegram_links is not None)

    @asynccontextmanager
    async def lifespan(_app):
        stop = asyncio.Event()
        workers = []
        if not demo_mode and scheduler_interval > 0:
            workers.append(asyncio.create_task(run_notification_jobs(stop, scheduler_interval, jobs)))
            if telegram_jobs:
                # Linking polls more often, so the bot answers a few seconds after Start.
                workers.append(asyncio.create_task(
                    run_notification_jobs(stop, telegram_poll_interval or scheduler_interval, telegram_jobs)))
        try:
            yield
        finally:
            stop.set()
            for worker in workers:
                await worker
            db.close()

    app = FastAPI(title="Student-Club Event Management System", lifespan=lifespan)
    app.state.db = db
    app.state.dispatcher = dispatcher
    app.state.event_bus = event_bus
    app.state.club_stats = club_stats
    app.include_router(make_auth_router(auth, current_user, demo_mode))
    app.include_router(clubs_router(clubs, current_user))
    app.include_router(events_router(events, current_user))
    app.include_router(registrations_router(registrations, current_user))
    app.include_router(notifications_router(
        outbox, dispatcher, current_user_id=current_user,
        demo_mode=demo_mode, telegram_links=telegram_links, contacts=contacts,
    ))
    app.include_router(media_router(media, current_user))
    app.mount("/static", FreshStaticFiles(directory=STATIC), name="static")
    app.mount(MEDIA_URL, MediaFiles(directory=images.directory), name="media")

    @app.get("/api/config", tags=["configuration"])
    def config():
        return {"demo_mode": demo_mode, "signup_enabled": not demo_mode and auth.signup_enabled()}

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC / "index.html")

    return app
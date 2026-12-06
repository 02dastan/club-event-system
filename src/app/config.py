"""Configuration read from the environment and an optional `.env` file.

Secrets such as the Telegram bot token and the SMTP password stay out of the code and out
of git: put them in `.env` next to `requirements.txt` (see `.env.example`). A variable that is
already set in the shell wins over the same name in `.env`.
"""
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ENV_FILE = PROJECT_ROOT / ".env"

SMTP_SECURITY_MODES = ("starttls", "ssl", "none")


def load_env_file(path: Optional[Path] = None) -> list[str]:
    """Copy KEY=VALUE lines from a `.env` file into os.environ and return the names loaded.

    Blank lines and lines starting with # are skipped, `export ` is allowed, and matching
    single or double quotes around a value are removed. Existing variables are not replaced.
    """
    if path is None:
        path = Path(os.getenv("CLUB_EVENTS_ENV_FILE") or DEFAULT_ENV_FILE)
    if not path.is_file():
        return []

    loaded = []
    for line_number, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        name, separator, value = line.partition("=")
        name = name.strip()
        if not separator or not name.replace("_", "").isalnum():
            raise ValueError(f"{path.name} line {line_number}: expected NAME=value")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if name not in os.environ:
            os.environ[name] = value
            loaded.append(name)
    return loaded


@dataclass(frozen=True)
class SmtpSettings:
    host: str
    port: int
    security: str            # "starttls", "ssl" or "none"
    username: Optional[str]
    password: Optional[str]
    from_address: str
    from_name: str
    timeout: float = 10.0

    def describe(self) -> str:
        login = f", login {self.username}" if self.username else ", no login"
        return f"{self.host}:{self.port} ({self.security.upper()}{login}), from {self.from_address}"


@dataclass(frozen=True)
class TelegramSettings:
    token: str
    username: Optional[str]  # found with getMe at start-up when it is not set


def _clean(value: Optional[str]) -> Optional[str]:
    value = (value or "").strip()
    return value or None


def smtp_settings(env: Mapping[str, str] = os.environ) -> Optional[SmtpSettings]:
    """Return SMTP settings, or None when e-mail delivery is not configured (no SMTP_HOST)."""
    host = _clean(env.get("SMTP_HOST"))
    if host is None:
        return None

    port_text = _clean(env.get("SMTP_PORT")) or "587"
    try:
        port = int(port_text)
    except ValueError:
        raise ValueError("SMTP_PORT must be a number such as 587 or 465") from None

    security = (_clean(env.get("SMTP_SECURITY")) or "").lower()
    if not security:
        security = {465: "ssl", 25: "none"}.get(port, "starttls")
    if security not in SMTP_SECURITY_MODES:
        raise ValueError("SMTP_SECURITY must be starttls, ssl or none")

    username = _clean(env.get("SMTP_USERNAME"))
    password = env.get("SMTP_PASSWORD") or None
    if username and not password:
        raise ValueError("Set SMTP_PASSWORD for SMTP_USERNAME")
    if password and not username:
        raise ValueError("Set SMTP_USERNAME for SMTP_PASSWORD")
    if password and host.lower().endswith(("gmail.com", "googlemail.com")):
        # Google shows app passwords in groups of four letters; the spaces are not part of it.
        password = password.replace(" ", "")

    from_address = _clean(env.get("SMTP_FROM")) or username or "events@sdu.edu.kz"
    from_name = _clean(env.get("SMTP_FROM_NAME")) or "SDU Club Events"
    return SmtpSettings(host, port, security, username, password, from_address, from_name)


def telegram_settings(env: Mapping[str, str] = os.environ) -> Optional[TelegramSettings]:
    """Return Telegram settings, or None when no bot token is configured."""
    token = _clean(env.get("TELEGRAM_BOT_TOKEN"))
    if token is None:
        return None
    username = _clean(env.get("TELEGRAM_BOT_USERNAME"))
    return TelegramSettings(token, username.removeprefix("@") if username else None)


def seconds(env: Mapping[str, str], name: str, default: float) -> float:
    value = _clean(env.get(name))
    if value is None:
        return default
    try:
        result = float(value)
    except ValueError:
        raise ValueError(f"{name} must be a number of seconds") from None
    if result < 0:
        raise ValueError(f"{name} cannot be negative")
    return result

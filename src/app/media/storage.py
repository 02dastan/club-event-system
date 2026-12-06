"""Media module: stores uploaded images on disk under random names.

Only JPEG, PNG and WebP files are accepted. The type is read from the file's first bytes,
not from its name or the browser's Content-Type, so a script renamed to .jpg is rejected.
"""
import secrets
from pathlib import Path
from typing import Optional

MAX_IMAGE_BYTES = 5 * 1024 * 1024


class InvalidImage(Exception):
    """The upload is not a supported image or is too large."""


def image_extension(data: bytes) -> Optional[str]:
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


class ImageStore:
    def __init__(self, directory: Path):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    def save(self, data: bytes) -> str:
        if not data:
            raise InvalidImage("Choose an image file.")
        if len(data) > MAX_IMAGE_BYTES:
            raise InvalidImage("The image must be 5 MB or smaller.")
        extension = image_extension(data)
        if extension is None:
            raise InvalidImage("Use a JPG, PNG or WebP image.")
        name = f"{secrets.token_hex(16)}.{extension}"
        (self.directory / name).write_bytes(data)
        return name

    def delete(self, name: Optional[str]) -> None:
        if not name:
            return
        path = self.directory / Path(name).name  # never leave the folder
        try:
            path.unlink()
        except FileNotFoundError:
            pass

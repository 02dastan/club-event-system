"""HTTP layer of the Media module.

The browser sends the image file itself as the request body (no multipart form), so no
extra package is needed.
"""
from contextlib import contextmanager
from typing import Callable

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles

from ..clubs.service import ClubNotFound
from ..events.service import EventNotFound
from ..users.access import PermissionDenied
from .service import MediaService
from .storage import MAX_IMAGE_BYTES, InvalidImage


@contextmanager
def translate_errors():
    try:
        yield
    except (EventNotFound, ClubNotFound) as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except InvalidImage as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except PermissionDenied as error:
        raise HTTPException(status_code=403, detail=str(error)) from error


async def read_image(request: Request) -> bytes:
    """Read the body, stopping as soon as it is larger than the limit."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "The image must be 5 MB or smaller.")
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > MAX_IMAGE_BYTES:
            raise HTTPException(413, "The image must be 5 MB or smaller.")
    return bytes(data)


def make_router(service: MediaService, current_user_id: Callable[..., int]) -> APIRouter:
    router = APIRouter(tags=["media"])
    actor = Depends(current_user_id)

    @router.get("/api/media")
    def media_urls():
        return service.urls()

    @router.put("/api/events/{event_id}/cover")
    async def set_event_cover(event_id: int, request: Request, user_id: int = actor):
        data = await read_image(request)
        with translate_errors():
            return {"url": service.set_event_cover(user_id, event_id, data)}

    @router.delete("/api/events/{event_id}/cover", status_code=204, response_class=Response)
    def remove_event_cover(event_id: int, user_id: int = actor):
        with translate_errors():
            service.remove_event_cover(user_id, event_id)

    @router.put("/api/clubs/{club_id}/logo")
    async def set_club_logo(club_id: int, request: Request, user_id: int = actor):
        data = await read_image(request)
        with translate_errors():
            return {"url": service.set_club_logo(user_id, club_id, data)}

    @router.delete("/api/clubs/{club_id}/logo", status_code=204, response_class=Response)
    def remove_club_logo(club_id: int, user_id: int = actor):
        with translate_errors():
            service.remove_club_logo(user_id, club_id)

    return router


class MediaFiles(StaticFiles):
    """Serves uploaded images. Names are random and never reused, so browsers may cache them."""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["X-Content-Type-Options"] = "nosniff"
        if response.status_code == 200:
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response

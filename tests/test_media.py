"""Event covers and club logos: who may upload, which files are accepted, where they go."""
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.media.storage import MAX_IMAGE_BYTES, ImageStore, InvalidImage, image_extension
from conftest import ORGANIZER, STUDENT_ONE, event_body

ADMIN = {"X-User-Id": "4"}
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 64


@pytest.fixture
def app_client(tmp_path, senders):
    app = create_app(":memory:", senders=senders, demo_mode=True, uploads_dir=tmp_path / "uploads")
    with TestClient(app) as client:
        yield client, tmp_path / "uploads"


def upload(client, path, data, headers, content_type="image/png"):
    return client.put(path, content=data, headers={**headers, "Content-Type": content_type})


def test_image_type_is_read_from_the_file_itself():
    assert (image_extension(PNG), image_extension(JPEG), image_extension(WEBP)) == ("png", "jpg", "webp")
    assert image_extension(b"<script>alert(1)</script>") is None
    assert image_extension(b"GIF89a....") is None


def test_store_rejects_bad_files_and_stays_in_its_folder(tmp_path):
    store = ImageStore(tmp_path)
    with pytest.raises(InvalidImage, match="JPG, PNG or WebP"):
        store.save(b"<html>not an image</html>")
    with pytest.raises(InvalidImage, match="5 MB"):
        store.save(PNG + b"\x00" * MAX_IMAGE_BYTES)
    with pytest.raises(InvalidImage):
        store.save(b"")

    (tmp_path.parent / "keep.txt").write_text("outside")
    store.delete("../keep.txt")
    assert (tmp_path.parent / "keep.txt").exists()


def test_organizer_uploads_replaces_and_removes_event_cover(app_client):
    client, folder = app_client
    event_id = client.post("/api/events", json=event_body(), headers=ORGANIZER).json()["id"]

    first = upload(client, f"/api/events/{event_id}/cover", PNG, ORGANIZER)
    assert first.status_code == 200, first.text
    url = first.json()["url"]
    assert url.startswith("/media/") and url.endswith(".png")
    assert client.get("/api/media").json()["events"] == {str(event_id): url}

    served = client.get(url)
    assert served.status_code == 200 and served.content == PNG
    assert served.headers["content-type"] == "image/png"
    assert served.headers["x-content-type-options"] == "nosniff"

    second = upload(client, f"/api/events/{event_id}/cover", JPEG, ORGANIZER, "image/jpeg").json()["url"]
    assert [p.name for p in folder.iterdir()] == [second.rsplit("/", 1)[1]]  # old file deleted

    assert client.delete(f"/api/events/{event_id}/cover", headers=ORGANIZER).status_code == 204
    assert client.get("/api/media").json()["events"] == {}
    assert list(folder.iterdir()) == []


def test_only_the_hosting_organizer_can_change_a_cover(app_client):
    client, folder = app_client
    event_id = client.post("/api/events", json=event_body(), headers=ORGANIZER).json()["id"]

    assert upload(client, f"/api/events/{event_id}/cover", PNG, STUDENT_ONE).status_code == 403
    assert upload(client, f"/api/events/{event_id}/cover", PNG, ADMIN).status_code == 403
    assert client.delete(f"/api/events/{event_id}/cover", headers=STUDENT_ONE).status_code == 403
    assert upload(client, "/api/events/999/cover", PNG, ORGANIZER).status_code == 404
    assert list(folder.iterdir()) == []


def test_upload_rejects_wrong_type_and_large_files(app_client):
    client, folder = app_client
    event_id = client.post("/api/events", json=event_body(), headers=ORGANIZER).json()["id"]

    fake = upload(client, f"/api/events/{event_id}/cover", b"<svg onload=alert(1)>", ORGANIZER, "image/png")
    assert (fake.status_code, fake.json()["detail"]) == (400, "Use a JPG, PNG or WebP image.")
    big = upload(client, f"/api/events/{event_id}/cover", PNG + b"\x00" * MAX_IMAGE_BYTES, ORGANIZER)
    assert big.status_code == 413
    assert list(folder.iterdir()) == []


def test_admin_and_club_organizer_can_set_club_logo(app_client):
    client, _ = app_client
    assert upload(client, "/api/clubs/1/logo", PNG, STUDENT_ONE).status_code == 403

    admin_url = upload(client, "/api/clubs/1/logo", WEBP, ADMIN, "image/webp").json()["url"]
    assert admin_url.endswith(".webp")
    organizer_url = upload(client, "/api/clubs/1/logo", PNG, ORGANIZER).json()["url"]
    assert client.get("/api/media").json()["clubs"] == {"1": organizer_url}

    assert client.delete("/api/clubs/1/logo", headers=ADMIN).status_code == 204
    assert client.get("/api/media").json()["clubs"] == {}
    assert upload(client, "/api/clubs/999/logo", PNG, ADMIN).status_code == 404


def test_denied_upload_is_audited(app_client):
    client, _ = app_client
    event_id = client.post("/api/events", json=event_body(), headers=ORGANIZER).json()["id"]
    upload(client, f"/api/events/{event_id}/cover", PNG, STUDENT_ONE)
    rows = client.app.state.db.execute("SELECT user_id, action FROM audit_log").fetchall()
    assert (2, "change event cover") in [(r["user_id"], r["action"]) for r in rows]


def test_uploads_folder_sits_next_to_the_database(tmp_path, senders):
    app = create_app(str(tmp_path / "club_events.db"), senders=senders, demo_mode=True)
    with TestClient(app):
        assert (tmp_path / "club_events_uploads").is_dir()


def test_static_files_are_revalidated_so_updates_show_up(app_client):
    client, _ = app_client
    for path in ("/static/style.css", "/static/app.js", "/static/img/hero.jpg"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-cache"

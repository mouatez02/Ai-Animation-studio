from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.testclient import TestClient
import pytest


def _media_client(media_dir):
    app = FastAPI()
    app.mount(
        "/media",
        StaticFiles(directory=str(media_dir.resolve()), follow_symlink=False),
        name="media",
    )
    return TestClient(app)


def test_media_static_mount_serves_files_inside_media_directory(tmp_path):
    media_dir = tmp_path / "media"
    media_dir.mkdir()
    (media_dir / "clip.mp4").write_bytes(b"video-payload")

    response = _media_client(media_dir).get("/media/clip.mp4")

    assert response.status_code == 200
    assert response.content == b"video-payload"


def test_media_static_mount_rejects_symlink_to_file_outside_media_directory(tmp_path):
    media_dir = tmp_path / "media"
    media_dir.mkdir()
    outside_file = tmp_path / "private.txt"
    outside_file.write_text("private-content", encoding="utf-8")
    link = media_dir / "external.txt"
    try:
        link.symlink_to(outside_file)
    except (NotImplementedError, OSError) as exc:
        pytest.skip(f"symlinks are unavailable on this platform: {exc}")

    response = _media_client(media_dir).get("/media/external.txt")

    assert response.status_code == 404
    assert b"private-content" not in response.content

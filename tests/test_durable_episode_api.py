from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.main import app
from app.api import routes


def _request_payload():
    return {
        "episode": {"brief": "A curious fox finds a lost star and returns it home."},
        "workflow": {},
        "positive_node_id": "6",
        "narrator_voice_id": "voice-test",
    }


def test_durable_job_create_and_status_are_persisted(monkeypatch, tmp_path):
    database = tmp_path / "jobs.sqlite3"
    media = tmp_path / "media"
    media.mkdir()
    monkeypatch.setattr(routes, "get_settings", lambda: SimpleNamespace(
        production_state_db=database, media_dir=media
    ))
    scheduled = []
    monkeypatch.setattr(routes, "run_durable_episode_job", lambda *args: scheduled.append(args))

    client = TestClient(app)
    response = client.post("/api/v1/episodes/production-jobs", json=_request_payload())
    assert response.status_code == 202
    created = response.json()
    assert created["status"] == "pending"
    assert len(scheduled) == 1

    status = client.get(created["status_url"])
    assert status.status_code == 200
    assert status.json()["production_id"] == created["production_id"]
    assert status.json()["status"] == "pending"
    assert status.json()["stages"] == []


def test_durable_job_resume_rejects_active_worker_lease(monkeypatch, tmp_path):
    from app.services.production_state import ProductionStateStore

    database = tmp_path / "jobs.sqlite3"
    media = tmp_path / "media"
    media.mkdir()
    monkeypatch.setattr(routes, "get_settings", lambda: SimpleNamespace(
        production_state_db=database, media_dir=media
    ))
    store = ProductionStateStore(database)
    state = store.create(_request_payload())
    store.claim(state["production_id"], "active-worker", lease_seconds=120)
    client = TestClient(app)

    response = client.post(
        f"/api/v1/episodes/production-jobs/{state['production_id']}/resume"
    )
    assert response.status_code == 409
    assert "active worker lease" in response.json()["detail"]

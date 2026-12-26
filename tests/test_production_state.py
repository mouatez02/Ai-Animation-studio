import sqlite3

import pytest

from app.services.production_state import (
    ProductionLeaseError,
    ProductionNotFoundError,
    ProductionStateConflictError,
    ProductionStateStore,
)


def test_production_request_and_stage_checkpoint_survive_store_recreation(tmp_path):
    database = tmp_path / "state" / "productions.sqlite3"
    store = ProductionStateStore(database)
    created = store.create({"episode": {"title": "Pilot"}, "fps": 60}, production_id="episode-1", now=10)

    store.claim("episode-1", "worker-a", lease_seconds=30, now=11)
    stage = store.start_stage("episode-1", "worker-a", "planning", now=12)
    store.complete_stage("episode-1", "worker-a", "planning", stage["attempt"], {"plan_id": "plan-1"}, now=13)

    reopened = ProductionStateStore(database)
    persisted = reopened.get("episode-1")

    assert created["request_hash"] == persisted["request_hash"]
    assert persisted["request"] == {"episode": {"title": "Pilot"}, "fps": 60}
    assert persisted["status"] == "running"
    assert persisted["error"] is None
    assert persisted["result"] is None
    assert "error_json" not in persisted
    assert "result_json" not in persisted
    assert reopened.list_stage_attempts("episode-1") == [
        {
            "stage_name": "planning",
            "attempt": 1,
            "status": "completed",
            "started_at": 12.0,
            "finished_at": 13.0,
            "outputs": {"plan_id": "plan-1"},
            "error": None,
        }
    ]


def test_claim_is_exclusive_until_lease_expires(tmp_path):
    store = ProductionStateStore(tmp_path / "state.sqlite3")
    store.create({"episode": "pilot"}, production_id="episode-1", now=1)

    store.claim("episode-1", "worker-a", lease_seconds=10, now=2)

    with pytest.raises(ProductionStateConflictError, match="cannot be claimed"):
        store.claim("episode-1", "worker-b", lease_seconds=10, now=3)


def test_expired_worker_lease_can_be_reclaimed_and_old_worker_is_fenced(tmp_path):
    store = ProductionStateStore(tmp_path / "state.sqlite3")
    store.create({"episode": "pilot"}, production_id="episode-1", now=1)
    store.claim("episode-1", "worker-a", lease_seconds=5, now=2)

    store.claim("episode-1", "worker-b", lease_seconds=10, now=8)

    with pytest.raises(ProductionLeaseError):
        store.start_stage("episode-1", "worker-a", "planning", now=8)
    assert store.get("episode-1")["lease_owner"] == "worker-b"


def test_stage_retry_keeps_prior_failed_attempt_and_records_new_attempt(tmp_path):
    store = ProductionStateStore(tmp_path / "state.sqlite3")
    store.create({"episode": "pilot"}, production_id="episode-1", now=1)
    store.claim("episode-1", "worker-a", lease_seconds=30, now=2)
    first = store.start_stage("episode-1", "worker-a", "assets", now=3)
    store.fail_stage("episode-1", "worker-a", "assets", first["attempt"], {"message": "provider timeout"}, now=4)

    store.claim("episode-1", "worker-b", lease_seconds=30, now=5)
    second = store.start_stage("episode-1", "worker-b", "assets", now=6)

    assert second["attempt"] == 2
    attempts = store.list_stage_attempts("episode-1")
    assert [item["status"] for item in attempts] == ["failed", "running"]


def test_finish_requires_no_running_stage_attempt(tmp_path):
    store = ProductionStateStore(tmp_path / "state.sqlite3")
    store.create({"episode": "pilot"}, production_id="episode-1", now=1)
    store.claim("episode-1", "worker-a", lease_seconds=30, now=2)
    store.start_stage("episode-1", "worker-a", "planning", now=3)

    with pytest.raises(ProductionStateConflictError, match="stage attempt is running"):
        store.finish("episode-1", "worker-a", {"video_url": "/media/final.mp4"}, now=4)


def test_finish_persists_result_and_releases_worker_lease(tmp_path):
    store = ProductionStateStore(tmp_path / "state.sqlite3")
    store.create({"episode": "pilot"}, production_id="episode-1", now=1)
    store.claim("episode-1", "worker-a", lease_seconds=30, now=2)

    result = store.finish("episode-1", "worker-a", {"video_url": "/media/final.mp4"}, now=3)

    assert result["status"] == "completed"
    assert result["result"] == {"video_url": "/media/final.mp4"}
    assert result["lease_owner"] is None
    with pytest.raises(ProductionStateConflictError):
        store.claim("episode-1", "worker-b", now=4)


def test_cancel_marks_running_stage_cancelled_and_releases_lease(tmp_path):
    store = ProductionStateStore(tmp_path / "state.sqlite3")
    store.create({"episode": "pilot"}, production_id="episode-1", now=1)
    store.claim("episode-1", "worker-a", lease_seconds=30, now=2)
    store.start_stage("episode-1", "worker-a", "render", now=3)

    result = store.cancel("episode-1", "worker-a", now=4)

    assert result["status"] == "cancelled"
    assert result["lease_owner"] is None
    assert store.list_stage_attempts("episode-1")[0]["status"] == "cancelled"


def test_missing_production_is_reported(tmp_path):
    store = ProductionStateStore(tmp_path / "state.sqlite3")
    with pytest.raises(ProductionNotFoundError):
        store.get("missing")


def test_non_json_request_is_rejected_before_persistence(tmp_path):
    store = ProductionStateStore(tmp_path / "state.sqlite3")
    with pytest.raises(ValueError, match="JSON-serializable"):
        store.create({"bad": object()})
    with pytest.raises(ProductionNotFoundError):
        store.get("invalid-request")


def test_expired_lease_closes_abandoned_stage_attempt_before_recovery(tmp_path):
    store = ProductionStateStore(tmp_path / "state.sqlite3")
    store.create({"episode": "pilot"}, production_id="episode-1", now=1)
    store.claim("episode-1", "worker-a", lease_seconds=5, now=2)
    first = store.start_stage("episode-1", "worker-a", "render", now=3)

    store.claim("episode-1", "worker-b", lease_seconds=20, now=8)
    second = store.start_stage("episode-1", "worker-b", "render", now=9)

    attempts = store.list_stage_attempts("episode-1")
    assert [item["attempt"] for item in attempts] == [first["attempt"], second["attempt"]]
    assert [item["status"] for item in attempts] == ["failed", "running"]
    assert attempts[0]["error"] == {"message": "Worker lease expired; stage attempt requires recovery."}


def test_repository_closes_sqlite_connection_after_each_operation(monkeypatch, tmp_path):
    store = ProductionStateStore(tmp_path / "state.sqlite3")
    store.create({"episode": "pilot"}, production_id="episode-1", now=1)
    original_connect = store._connect
    opened = []

    def tracked_connect():
        connection = original_connect()
        opened.append(connection)
        return connection

    monkeypatch.setattr(store, "_connect", tracked_connect)
    store.get("episode-1")

    assert len(opened) == 1
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        opened[0].execute("SELECT 1")

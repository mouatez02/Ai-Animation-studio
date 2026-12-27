import asyncio
import time

import pytest

from app.services.durable_production_executor import DurableProductionExecutor
from app.services.production_stage_contracts import EPISODE_PRODUCTION_STAGES
from app.services.production_state import ProductionStateStore


def _handlers(calls, *, fail_stage=None):
    handlers = {}
    for stage in EPISODE_PRODUCTION_STAGES:
        def handler(previous, stage_name=stage):
            calls[stage_name] = calls.get(stage_name, 0) + 1
            if stage_name == fail_stage:
                raise RuntimeError("simulated provider interruption")
            return {"stage": stage_name, "completed_before": sorted(previous)}
        handlers[stage] = handler
    return handlers


def test_executor_persists_each_stage_and_finishes(tmp_path):
    store = ProductionStateStore(tmp_path / "state.sqlite3")
    store.create({"episode": {"title": "Pilot"}}, production_id="episode-1")
    calls = {}
    executor = DurableProductionExecutor(
        store, tmp_path / "media", lease_seconds=3, renew_interval_seconds=0.2
    )

    result = asyncio.run(executor.execute("episode-1", _handlers(calls), worker_id="worker-a"))

    assert result["status"] == "completed"
    assert result["result"]["stages"]["final_quality_control"]["stage"] == "final_quality_control"
    assert calls == {stage: 1 for stage in EPISODE_PRODUCTION_STAGES}
    attempts = store.list_stage_attempts("episode-1")
    assert len(attempts) == len(EPISODE_PRODUCTION_STAGES)
    assert all(item["status"] == "completed" for item in attempts)


def test_executor_resumes_after_failed_stage_without_repeating_successful_stages(tmp_path):
    store = ProductionStateStore(tmp_path / "state.sqlite3")
    store.create({"episode": {"title": "Pilot"}}, production_id="episode-resume")
    calls = {}
    executor = DurableProductionExecutor(
        store, tmp_path / "media", lease_seconds=3, renew_interval_seconds=0.2
    )

    with pytest.raises(RuntimeError, match="simulated provider interruption"):
        asyncio.run(executor.execute(
            "episode-resume",
            _handlers(calls, fail_stage="audio_generation"),
            worker_id="worker-a",
        ))

    failed_state = store.get("episode-resume")
    assert failed_state["status"] == "failed"
    assert calls["episode_planning"] == 1
    assert calls["plan_preflight"] == 1
    assert calls["audio_generation"] == 1

    result = asyncio.run(executor.execute(
        "episode-resume", _handlers(calls), worker_id="worker-b"
    ))

    assert result["status"] == "completed"
    assert all(calls[stage] == 1 for stage in EPISODE_PRODUCTION_STAGES[:4])
    assert calls["audio_generation"] == 2
    assert all(calls[stage] == 1 for stage in EPISODE_PRODUCTION_STAGES[5:])


def test_executor_rejects_incomplete_handler_registry_before_claim(tmp_path):
    store = ProductionStateStore(tmp_path / "state.sqlite3")
    store.create({}, production_id="episode-invalid")
    executor = DurableProductionExecutor(store, tmp_path / "media")
    with pytest.raises(ValueError, match="handlers mismatch"):
        asyncio.run(executor.execute("episode-invalid", {}))
    assert store.get("episode-invalid")["status"] == "pending"


def test_executor_supports_async_stage_handlers(tmp_path):
    store = ProductionStateStore(tmp_path / "state.sqlite3")
    store.create({}, production_id="episode-async")
    handlers = {}
    for stage in EPISODE_PRODUCTION_STAGES:
        async def handler(previous, stage_name=stage):
            await asyncio.sleep(0)
            return {"stage": stage_name}
        handlers[stage] = handler

    result = asyncio.run(DurableProductionExecutor(
        store, tmp_path / "media", lease_seconds=3, renew_interval_seconds=0.2
    ).execute("episode-async", handlers, worker_id="worker-async"))

    assert result["status"] == "completed"
    assert len(store.list_stage_attempts("episode-async")) == len(EPISODE_PRODUCTION_STAGES)


def test_executor_renews_lease_while_sync_stage_blocks_event_loop(tmp_path):
    from app.services.production_state import ProductionStateConflictError

    store = ProductionStateStore(tmp_path / "heartbeat-during-stage.sqlite3")
    store.create({}, production_id="long-stage")
    executor = DurableProductionExecutor(
        store, tmp_path / "media", lease_seconds=0.15, renew_interval_seconds=0.03
    )
    competing_claims = []

    def slow_handler(previous):
        time.sleep(0.35)
        try:
            store.claim("long-stage", "competing-worker", lease_seconds=1)
        except ProductionStateConflictError:
            competing_claims.append("rejected")
        return {"ok": True}

    handlers = _handlers({})
    handlers["episode_planning"] = slow_handler

    result = asyncio.run(
        executor.execute("long-stage", handlers, worker_id="long-stage-worker")
    )

    assert result["status"] == "completed"
    assert competing_claims == ["rejected"]
    assert store.get("long-stage")["status"] == "completed"

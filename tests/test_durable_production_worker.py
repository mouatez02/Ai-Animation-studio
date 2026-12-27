import asyncio
import threading

import pytest

from app.services.production_state import ProductionStateStore
from app.services.production_worker import DurableProductionWorker


def test_worker_discovers_pending_and_expired_jobs_but_not_failed_jobs(tmp_path):
    store = ProductionStateStore(tmp_path / "worker.sqlite3")
    store.create({}, production_id="pending")
    store.create({}, production_id="expired")
    store.create({}, production_id="failed")
    store.create({}, production_id="active")
    store.claim("expired", "old-worker", lease_seconds=1, now=10)
    store.claim("active", "live-worker", lease_seconds=100, now=10)
    store.claim("failed", "failed-worker", lease_seconds=2, now=10)
    attempt = store.start_stage("failed", "failed-worker", "planning", now=10)
    store.fail_stage("failed", "failed-worker", "planning", attempt["attempt"], {"message": "x"}, now=11)

    assert store.list_runnable(now=12) == ["pending", "expired"]


def test_worker_requeues_failed_job_only_when_requested(tmp_path):
    store = ProductionStateStore(tmp_path / "worker.sqlite3")
    store.create({}, production_id="retry")
    store.claim("retry", "worker", lease_seconds=10)
    attempt = store.start_stage("retry", "worker", "planning")
    store.fail_stage("retry", "worker", "planning", attempt["attempt"], {"message": "provider error"})

    assert store.list_runnable() == []
    assert store.requeue("retry")["status"] == "pending"
    assert store.list_runnable() == ["retry"]


def test_worker_respects_local_concurrency_bound(tmp_path, monkeypatch):
    import app.services.production_worker as worker_module

    store = ProductionStateStore(tmp_path / "worker.sqlite3")
    for production_id in ("one", "two", "three"):
        store.create({}, production_id=production_id)
    started = []
    release = threading.Event()

    def blocked_runner(production_id, database_path, media_root):
        started.append(production_id)
        owner = f"test-{production_id}"
        store.claim(production_id, owner)
        release.wait(timeout=2)
        store.finish(production_id, owner, {"ok": True})

    monkeypatch.setattr(worker_module, "run_durable_episode_job", blocked_runner)
    worker = DurableProductionWorker(store, tmp_path / "media", max_concurrency=2)
    async def scenario():
        assert await worker.run_once() == 2
        await asyncio.sleep(0.05)
        assert len(worker._active) == 2
        assert len(started) <= 2
        release.set()
        await asyncio.gather(*worker._active.values())
        assert await worker.run_once() == 1
        release.set()
        await asyncio.gather(*worker._active.values())

    asyncio.run(scenario())


def test_expired_requeue_preserves_running_attempt_for_claim_recovery(tmp_path):
    store = ProductionStateStore(tmp_path / "worker.sqlite3")
    store.create({}, production_id="interrupted")
    store.claim("interrupted", "old-worker", lease_seconds=1, now=10)
    attempt = store.start_stage("interrupted", "old-worker", "planning", now=10)

    state = store.requeue("interrupted", now=12)
    assert state["status"] == "running"
    assert store.list_runnable(now=12) == ["interrupted"]

    store.claim("interrupted", "new-worker", lease_seconds=30, now=12)
    attempts = store.list_stage_attempts("interrupted")
    assert attempts[0]["status"] == "failed"
    assert attempts[0]["attempt"] == attempt["attempt"]


def test_worker_skips_local_active_jobs_without_starving_later_pending_jobs(tmp_path, monkeypatch):
    import app.services.production_worker as worker_module

    store = ProductionStateStore(tmp_path / "worker-starvation.sqlite3")
    for production_id in ("first", "second", "third"):
        store.create({}, production_id=production_id)

    started = []
    release = threading.Event()

    def blocked_runner(production_id, database_path, media_root):
        started.append(production_id)
        owner = f"worker-{production_id}"
        store.claim(production_id, owner)
        release.wait(timeout=2)
        store.finish(production_id, owner, {"ok": True})

    monkeypatch.setattr(worker_module, "run_durable_episode_job", blocked_runner)
    worker = DurableProductionWorker(store, tmp_path / "media", max_concurrency=2)

    async def scenario():
        assert await worker.run_once() == 2
        await asyncio.sleep(0.05)
        store.create({}, production_id="fourth")
        assert await worker.run_once() == 0
        assert set(started) == {"first", "second"}
        release.set()
        await asyncio.gather(*worker._active.values())
        assert await worker.run_once() == 2
        await asyncio.gather(*worker._active.values())

    asyncio.run(scenario())


def test_list_runnable_excludes_ids_using_parameterized_query(tmp_path):
    store = ProductionStateStore(tmp_path / "worker-exclude.sqlite3")
    for production_id in ("one", "two", "three"):
        store.create({}, production_id=production_id)

    assert store.list_runnable(limit=2, exclude_ids={"one"}) == ["two", "three"]


def _competing_process_claim(database_path, barrier, outcomes):
    from app.services.production_state import ProductionStateConflictError, ProductionStateStore

    store = ProductionStateStore(database_path)
    barrier.wait(timeout=10)
    try:
        store.claim("shared-job", "process-worker", lease_seconds=30)
        outcomes.put("claimed")
    except ProductionStateConflictError:
        outcomes.put("rejected")


def test_two_processes_cannot_claim_the_same_production(tmp_path):
    import multiprocessing

    database_path = str(tmp_path / "multi-worker.sqlite3")
    store = ProductionStateStore(database_path)
    store.create({}, production_id="shared-job")

    context = multiprocessing.get_context("spawn")
    barrier = context.Barrier(2)
    outcomes = context.Queue()
    processes = [
        context.Process(target=_competing_process_claim, args=(database_path, barrier, outcomes))
        for _ in range(2)
    ]
    for process in processes:
        process.start()
    for process in processes:
        process.join(timeout=15)
        assert process.exitcode == 0

    results = sorted(outcomes.get(timeout=2) for _ in processes)
    assert results == ["claimed", "rejected"]
    assert store.get("shared-job")["status"] == "running"


def test_expired_worker_cannot_complete_stage_after_replacement_claim(tmp_path):
    from app.services.production_state import ProductionLeaseError

    store = ProductionStateStore(tmp_path / "lease-fencing.sqlite3")
    store.create({}, production_id="fenced")
    store.claim("fenced", "old-worker", lease_seconds=1, now=10)
    old_attempt = store.start_stage("fenced", "old-worker", "planning", now=10)

    store.claim("fenced", "replacement-worker", lease_seconds=30, now=12)

    with pytest.raises(ProductionLeaseError):
        store.complete_stage(
            "fenced",
            "old-worker",
            "planning",
            old_attempt["attempt"],
            {"stale": True},
            now=12,
        )

    new_attempt = store.start_stage("fenced", "replacement-worker", "planning", now=12)
    assert new_attempt["attempt"] == old_attempt["attempt"] + 1


def test_worker_shutdown_waits_for_active_jobs_and_does_not_schedule_more(tmp_path, monkeypatch):
    import app.services.production_worker as worker_module

    store = ProductionStateStore(tmp_path / "worker-shutdown.sqlite3")
    store.create({}, production_id="active")
    store.create({}, production_id="queued")
    started = []
    release = threading.Event()
    entered = threading.Event()

    def blocked_runner(production_id, database_path, media_root):
        started.append(production_id)
        owner = f"shutdown-{production_id}"
        store.claim(production_id, owner)
        entered.set()
        release.wait(timeout=3)
        store.finish(production_id, owner, {"ok": True})

    monkeypatch.setattr(worker_module, "run_durable_episode_job", blocked_runner)
    worker = DurableProductionWorker(store, tmp_path / "media", poll_interval_seconds=0.01)

    async def scenario():
        serving = asyncio.create_task(worker.serve())
        assert await asyncio.to_thread(entered.wait, 1)
        worker.stop()
        await asyncio.sleep(0.05)
        assert not serving.done(), "serve() must drain active work before returning"
        assert await worker.run_once() == 0, "stopping workers must not accept new jobs"
        assert started == ["active"]
        release.set()
        await asyncio.wait_for(serving, timeout=2)
        assert store.get("active")["status"] == "completed"
        assert store.get("queued")["status"] == "pending"

    asyncio.run(scenario())


def test_worker_stop_before_serve_prevents_initial_dispatch(tmp_path, monkeypatch):
    import app.services.production_worker as worker_module

    store = ProductionStateStore(tmp_path / "worker-prestop.sqlite3")
    store.create({}, production_id="queued")
    started = []
    monkeypatch.setattr(
        worker_module,
        "run_durable_episode_job",
        lambda *args: started.append(args[0]),
    )
    worker = DurableProductionWorker(store, tmp_path / "media")
    worker.stop()

    asyncio.run(worker.serve())

    assert started == []
    assert store.get("queued")["status"] == "pending"

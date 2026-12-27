"""Process-boundary recovery tests for durable production execution."""
import os
import subprocess
import sys
from pathlib import Path

from app.services.production_stage_contracts import EPISODE_PRODUCTION_STAGES
from app.services.production_state import ProductionStateStore


_CHILD = r"""
import asyncio
import json
import sys
from pathlib import Path
from app.services.durable_production_executor import DurableProductionExecutor
from app.services.production_stage_contracts import EPISODE_PRODUCTION_STAGES
from app.services.production_state import ProductionStateStore

database, media_root, log_path, fail_stage = sys.argv[1:]
store = ProductionStateStore(database)
calls = []
handlers = {}
for stage in EPISODE_PRODUCTION_STAGES:
    def handler(previous, stage_name=stage):
        calls.append(stage_name)
        with open(log_path, "a", encoding="utf-8") as stream:
            stream.write(stage_name + "\n")
        if stage_name == fail_stage:
            raise RuntimeError("simulated process interruption at " + stage_name)
        return {"stage": stage_name, "previous": sorted(previous)}
    handlers[stage] = handler

try:
    asyncio.run(DurableProductionExecutor(
        store, media_root, lease_seconds=5, renew_interval_seconds=0.5
    ).execute("restart-case", handlers))
except RuntimeError:
    if not fail_stage:
        raise
"""


def _run_child(database, media_root, log_path, fail_stage):
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        filter(None, [str(Path.cwd()), env.get("PYTHONPATH", "")])
    )
    return subprocess.run(
        [
            sys.executable,
            "-c",
            _CHILD,
            str(database),
            str(media_root),
            str(log_path),
            fail_stage,
        ],
        cwd=Path.cwd(),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def test_new_process_resumes_after_previous_process_exits(tmp_path):
    database = tmp_path / "production.sqlite3"
    media_root = tmp_path / "media"
    media_root.mkdir()
    log_path = tmp_path / "stage-calls.log"
    ProductionStateStore(database).create(
        {"episode": {"title": "Restart integration"}}, production_id="restart-case"
    )

    first = _run_child(database, media_root, log_path, "audio_generation")
    assert first.returncode == 0, first.stderr
    state_after_exit = ProductionStateStore(database).get("restart-case")
    assert state_after_exit["status"] == "failed"

    first_calls = log_path.read_text(encoding="utf-8").splitlines()
    assert first_calls == list(EPISODE_PRODUCTION_STAGES[:5])

    second = _run_child(database, media_root, log_path, "")
    assert second.returncode == 0, second.stderr
    final_state = ProductionStateStore(database).get("restart-case")
    assert final_state["status"] == "completed"

    all_calls = log_path.read_text(encoding="utf-8").splitlines()
    assert all_calls == [
        *EPISODE_PRODUCTION_STAGES[:5],
        *EPISODE_PRODUCTION_STAGES[4:],
    ]
    attempts = ProductionStateStore(database).list_stage_attempts("restart-case")
    latest = {stage: max((item for item in attempts if item["stage_name"] == stage), key=lambda item: item["attempt"]) for stage in EPISODE_PRODUCTION_STAGES}
    assert all(item["status"] == "completed" for item in latest.values())
    assert len(attempts) == len(EPISODE_PRODUCTION_STAGES) + 1
    assert sum(item["status"] == "failed" for item in attempts) == 1

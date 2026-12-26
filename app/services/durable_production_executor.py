"""Durable, stage-by-stage production executor.

This generic coordinator is intentionally separate from the legacy episode
pipeline. It provides the execution contract that concrete episode-stage
adapters can use after their inputs/outputs have been wired and integration
tests cover the external providers.
"""
from __future__ import annotations

import inspect
import uuid
from pathlib import Path
from typing import Any, Awaitable, Callable

from app.services.production_lease import ProductionLeaseHeartbeat
from app.services.production_recovery import plan_production_recovery
from app.services.production_stage_contracts import (
    EPISODE_PRODUCTION_STAGES,
    make_stage_checkpoint,
    read_stage_checkpoint,
)
from app.services.production_state import ProductionStateStore


StageHandler = Callable[[dict[str, Any]], Any | Awaitable[Any]]


class DurableProductionExecutor:
    """Execute registered stages with leases, durable attempts and verified reuse."""

    def __init__(
        self,
        store: ProductionStateStore,
        media_root: str | Path,
        *,
        lease_seconds: float = 60.0,
        renew_interval_seconds: float | None = None,
    ) -> None:
        self.store = store
        self.media_root = Path(media_root)
        self.lease_seconds = lease_seconds
        self.renew_interval_seconds = renew_interval_seconds

    async def execute(
        self,
        production_id: str,
        handlers: dict[str, StageHandler],
        *,
        worker_id: str | None = None,
    ) -> dict[str, Any]:
        """Claim and execute a production, resuming only verified checkpoints.

        Handlers receive a mapping of all earlier reusable stage payloads and
        return a JSON-compatible value. They may be synchronous or asynchronous.
        Every returned value is checkpointed before the next stage begins.
        """
        unknown = set(handlers) - set(EPISODE_PRODUCTION_STAGES)
        missing = set(EPISODE_PRODUCTION_STAGES) - set(handlers)
        if unknown or missing:
            raise ValueError(
                f"Stage handlers mismatch; missing={sorted(missing)}, unknown={sorted(unknown)}"
            )

        owner = worker_id or str(uuid.uuid4())
        self.store.claim(production_id, owner, lease_seconds=self.lease_seconds)
        heartbeat_options: dict[str, Any] = {"lease_seconds": self.lease_seconds}
        if self.renew_interval_seconds is not None:
            heartbeat_options["renew_interval_seconds"] = self.renew_interval_seconds

        with ProductionLeaseHeartbeat(
            self.store, production_id, owner, **heartbeat_options
        ) as heartbeat:
            attempts = self.store.list_stage_attempts(production_id)
            recovery = plan_production_recovery(
                list(EPISODE_PRODUCTION_STAGES), attempts, self.media_root
            )
            reusable = {
                stage: read_stage_checkpoint(stage, checkpoint, self.media_root)
                for stage, checkpoint in recovery["reusable_checkpoints"].items()
            }

            for stage_name in EPISODE_PRODUCTION_STAGES:
                if stage_name in reusable:
                    continue

                heartbeat.assert_alive()
                attempt = self.store.start_stage(production_id, owner, stage_name)
                try:
                    output = handlers[stage_name](dict(reusable))
                    if inspect.isawaitable(output):
                        output = await output
                    heartbeat.assert_alive()
                    checkpoint = make_stage_checkpoint(stage_name, output, self.media_root)
                    self.store.complete_stage(
                        production_id, owner, stage_name, attempt["attempt"], checkpoint
                    )
                    reusable[stage_name] = output
                except BaseException as exc:
                    # A worker that lost its lease must not write a stale failure
                    # over the state now owned by a replacement worker.
                    try:
                        heartbeat.assert_alive()
                        self.store.fail_stage(
                            production_id,
                            owner,
                            stage_name,
                            attempt["attempt"],
                            {"type": type(exc).__name__, "message": str(exc)[:2000]},
                        )
                    except BaseException:
                        pass
                    raise

            heartbeat.assert_alive()
            result = {"stages": reusable}

        # Stop the heartbeat before the terminal transition. finish() clears
        # lease ownership, so renewing after that point would look like a lost
        # lease and incorrectly turn a successful run into an exception.
        return self.store.finish(production_id, owner, result)

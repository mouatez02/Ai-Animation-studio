"""Background entry point for opt-in durable episode jobs."""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from app.models.full_episode import FullEpisodeProductionRequest
from app.services.durable_production_executor import DurableProductionExecutor
from app.services.episode_stage_adapters import build_episode_stage_handlers
from app.services.production_state import ProductionStateStore

logger = logging.getLogger(__name__)


def run_durable_episode_job(
    production_id: str, database_path: str | Path, media_root: str | Path
) -> None:
    """Run one persisted job; failures are already recorded by the executor."""
    store = ProductionStateStore(database_path)
    try:
        state = store.get(production_id)
        request = FullEpisodeProductionRequest.model_validate(state["request"])
        handlers = build_episode_stage_handlers(request)
        executor = DurableProductionExecutor(store, media_root)
        asyncio.run(executor.execute(production_id, handlers))
    except Exception:
        # BackgroundTasks must not turn a recorded job failure into an
        # unhandled ASGI response error. The durable state is the source of truth.
        logger.exception("Durable episode job %s stopped; inspect its persisted status", production_id)

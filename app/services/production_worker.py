"""Dedicated polling worker for durable episode production jobs.

Run separately from the API process with:
    python -m app.services.production_worker
"""
from __future__ import annotations

import asyncio
import logging
import os
import signal
import socket
import uuid

from app.core.config import get_settings
from app.services.durable_episode_jobs import run_durable_episode_job
from app.services.production_state import ProductionStateStore

logger = logging.getLogger(__name__)


class DurableProductionWorker:
    """Poll SQLite and execute at most max_concurrency jobs in this process."""

    def __init__(
        self,
        store: ProductionStateStore,
        media_root,
        *,
        max_concurrency: int = 1,
        poll_interval_seconds: float = 1.0,
        worker_id: str | None = None,
    ) -> None:
        if max_concurrency < 1:
            raise ValueError("max_concurrency must be at least one.")
        if poll_interval_seconds <= 0:
            raise ValueError("poll_interval_seconds must be positive.")
        self.store = store
        self.media_root = media_root
        self.max_concurrency = max_concurrency
        self.poll_interval_seconds = poll_interval_seconds
        self.worker_id = worker_id or f"{socket.gethostname()}-{uuid.uuid4()}"
        self._active: dict[str, asyncio.Task] = {}
        self._stopping = asyncio.Event()

    async def run_once(self) -> int:
        """Schedule newly visible jobs without exceeding this worker's bound."""
        if self._stopping.is_set():
            return 0
        available = self.max_concurrency - len(self._active)
        if available <= 0:
            return 0
        scheduled = 0
        for production_id in self.store.list_runnable(
            limit=available, exclude_ids=set(self._active)
        ):
            if production_id in self._active or len(self._active) >= self.max_concurrency:
                continue
            task = asyncio.create_task(self._execute(production_id))
            self._active[production_id] = task
            task.add_done_callback(lambda done, key=production_id: self._task_finished(key, done))
            scheduled += 1
        return scheduled

    def _task_finished(self, production_id: str, task: asyncio.Task) -> None:
        self._active.pop(production_id, None)
        if task.cancelled():
            logger.warning("Durable production job %s worker task was cancelled", production_id)
            return
        error = task.exception()
        if error is not None:
            logger.error(
                "Durable production worker task failed for %s",
                production_id,
                exc_info=(type(error), error, error.__traceback__),
            )

    async def _execute(self, production_id: str) -> None:
        # The executor performs the atomic SQLite lease claim. A competing
        # worker may observe the same candidate, but cannot acquire its lease.
        await asyncio.to_thread(
            run_durable_episode_job,
            production_id,
            self.store.database_path,
            self.media_root,
        )

    async def serve(self) -> None:
        logger.info(
            "Durable production worker %s started (concurrency=%s)",
            self.worker_id,
            self.max_concurrency,
        )
        while not self._stopping.is_set():
            await self.run_once()
            try:
                await asyncio.wait_for(
                    self._stopping.wait(), timeout=self.poll_interval_seconds
                )
            except asyncio.TimeoutError:
                pass
        if self._active:
            await asyncio.gather(*self._active.values(), return_exceptions=True)
        logger.info("Durable production worker %s stopped", self.worker_id)

    def stop(self) -> None:
        self._stopping.set()


async def _main() -> None:
    settings = get_settings()
    store = ProductionStateStore(settings.production_state_db)
    concurrency = int(os.getenv("PRODUCTION_WORKER_CONCURRENCY", "1"))
    poll_interval = float(os.getenv("PRODUCTION_WORKER_POLL_SECONDS", "1"))
    worker = DurableProductionWorker(
        store,
        settings.media_dir,
        max_concurrency=concurrency,
        poll_interval_seconds=poll_interval,
    )
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, worker.stop)
        except NotImplementedError:
            pass
    await worker.serve()


if __name__ == "__main__":
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    asyncio.run(_main())

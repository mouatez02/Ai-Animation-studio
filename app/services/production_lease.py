"""Background renewal for long-running production worker leases."""
from __future__ import annotations

import threading
from typing import Any


class ProductionLeaseHeartbeatError(RuntimeError):
    """Raised when a worker can no longer prove ownership of its production lease."""


class ProductionLeaseHeartbeat:
    """Renew a production lease on a dedicated thread while work is running.

    A dedicated thread is intentional: some production stages invoke synchronous
    renderers that may block the asyncio event loop for a long time. The caller
    must call :meth:`assert_alive` between stages; state-store writes remain
    fenced even if a long-running provider call cannot be interrupted promptly.
    """

    def __init__(
        self,
        store: Any,
        production_id: str,
        worker_id: str,
        *,
        lease_seconds: float = 60.0,
        renew_interval_seconds: float | None = None,
    ) -> None:
        if not production_id or not worker_id:
            raise ValueError("production_id and worker_id are required.")
        if lease_seconds <= 0:
            raise ValueError("lease_seconds must be positive.")
        interval = renew_interval_seconds if renew_interval_seconds is not None else lease_seconds / 3
        if interval <= 0 or interval >= lease_seconds:
            raise ValueError("renew_interval_seconds must be positive and shorter than the lease.")
        self.store = store
        self.production_id = production_id
        self.worker_id = worker_id
        self.lease_seconds = float(lease_seconds)
        self.renew_interval_seconds = float(interval)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._failure: BaseException | None = None

    def __enter__(self) -> "ProductionLeaseHeartbeat":
        if self._thread is not None:
            raise RuntimeError("Lease heartbeat cannot be started more than once.")
        self._thread = threading.Thread(
            target=self._renew_loop,
            name=f"production-lease-{self.production_id}",
            daemon=True,
        )
        self._thread.start()
        return self

    def _renew_loop(self) -> None:
        while not self._stop.wait(self.renew_interval_seconds):
            try:
                self.store.renew_lease(
                    self.production_id,
                    self.worker_id,
                    lease_seconds=self.lease_seconds,
                )
            except BaseException as exc:
                self._failure = exc
                self._stop.set()
                return

    def assert_alive(self) -> None:
        """Fail closed after a renewal error; call between every production stage."""
        if self._failure is not None:
            raise ProductionLeaseHeartbeatError(
                f"Production lease renewal failed for {self.production_id}."
            ) from self._failure
        if self._thread is None or not self._thread.is_alive():
            raise ProductionLeaseHeartbeatError("Production lease heartbeat is not running.")

    def __exit__(self, exc_type, exc, traceback) -> bool:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=self.renew_interval_seconds + 1.0)
            if self._thread.is_alive() and exc is None:
                raise ProductionLeaseHeartbeatError("Production lease heartbeat did not stop cleanly.")
        if exc is None:
            self.assert_alive()
        return False

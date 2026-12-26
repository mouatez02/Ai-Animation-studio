import threading

import pytest

from app.services.production_lease import (
    ProductionLeaseHeartbeat,
    ProductionLeaseHeartbeatError,
)


class FakeStore:
    def __init__(self, error=None):
        self.calls = []
        self.called = threading.Event()
        self.error = error

    def renew_lease(self, production_id, worker_id, *, lease_seconds):
        self.calls.append((production_id, worker_id, lease_seconds))
        self.called.set()
        if self.error is not None:
            raise self.error


def test_heartbeat_renews_on_background_thread_and_stops_cleanly():
    store = FakeStore()
    with ProductionLeaseHeartbeat(
        store,
        "episode-1",
        "worker-1",
        lease_seconds=0.2,
        renew_interval_seconds=0.02,
    ) as heartbeat:
        assert store.called.wait(timeout=1)
        heartbeat.assert_alive()

    count_after_exit = len(store.calls)
    assert count_after_exit >= 1


def test_heartbeat_fails_closed_when_lease_renewal_is_rejected():
    store = FakeStore(RuntimeError("lease expired"))
    heartbeat = ProductionLeaseHeartbeat(
        store,
        "episode-1",
        "worker-1",
        lease_seconds=0.2,
        renew_interval_seconds=0.02,
    )
    with pytest.raises(ProductionLeaseHeartbeatError, match="renewal failed") as raised:
        with heartbeat:
            assert store.called.wait(timeout=1)
            heartbeat.assert_alive()
    assert isinstance(raised.value.__cause__, RuntimeError)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"production_id": "", "worker_id": "worker"},
        {"production_id": "episode", "worker_id": ""},
        {"production_id": "episode", "worker_id": "worker", "lease_seconds": 0},
        {"production_id": "episode", "worker_id": "worker", "lease_seconds": 1, "renew_interval_seconds": 1},
    ],
)
def test_heartbeat_rejects_invalid_configuration(kwargs):
    kwargs.setdefault("lease_seconds", 1)
    with pytest.raises(ValueError):
        ProductionLeaseHeartbeat(FakeStore(), **kwargs)


def test_heartbeat_cannot_be_started_twice():
    heartbeat = ProductionLeaseHeartbeat(
        FakeStore(),
        "episode-1",
        "worker-1",
        lease_seconds=0.2,
        renew_interval_seconds=0.02,
    )
    with heartbeat:
        with pytest.raises(RuntimeError, match="more than once"):
            heartbeat.__enter__()

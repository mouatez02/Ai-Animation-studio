"""Durable SQLite state for resumable episode-production jobs.

This module deliberately does not orchestrate media generation. It provides the
transactional persistence and worker-lease primitives that a later orchestration
change can use without changing the existing production endpoint yet.
"""
from __future__ import annotations

import hashlib
from contextlib import contextmanager
import json
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any


PRODUCTION_STATES = frozenset({"pending", "running", "completed", "failed", "cancelled"})
STAGE_STATES = frozenset({"running", "completed", "failed", "cancelled"})


class ProductionStateError(RuntimeError):
    """Base error for invalid production-state operations."""


class ProductionNotFoundError(ProductionStateError):
    """Raised when a production ID does not exist."""


class ProductionLeaseError(ProductionStateError):
    """Raised when a worker does not own a live production lease."""


class ProductionStateConflictError(ProductionStateError):
    """Raised when a state transition conflicts with the persisted state."""


class ProductionStateStore:
    """Small SQLite repository with atomic worker claims and stage checkpoints."""

    def __init__(self, database_path: str | Path, *, busy_timeout_seconds: float = 10.0):
        self.database_path = Path(database_path)
        self.busy_timeout_seconds = busy_timeout_seconds
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            str(self.database_path),
            timeout=self.busy_timeout_seconds,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(f"PRAGMA busy_timeout = {int(self.busy_timeout_seconds * 1000)}")
        return connection

    @contextmanager
    def _connection(self):
        """Commit successful transactions and always close the SQLite handle."""
        connection = self._connect()
        try:
            yield connection
            if connection.in_transaction:
                connection.commit()
        except BaseException:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connection() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS productions (
                    production_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL CHECK (status IN ('pending','running','completed','failed','cancelled')),
                    request_json TEXT NOT NULL,
                    request_sha256 TEXT NOT NULL,
                    current_stage TEXT,
                    lease_owner TEXT,
                    lease_expires_at REAL,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    error_json TEXT,
                    result_json TEXT
                );

                CREATE TABLE IF NOT EXISTS production_stage_attempts (
                    production_id TEXT NOT NULL REFERENCES productions(production_id) ON DELETE CASCADE,
                    stage_name TEXT NOT NULL,
                    attempt INTEGER NOT NULL CHECK (attempt > 0),
                    status TEXT NOT NULL CHECK (status IN ('running','completed','failed','cancelled')),
                    outputs_json TEXT,
                    started_at REAL NOT NULL,
                    finished_at REAL,
                    error_json TEXT,
                    PRIMARY KEY (production_id, stage_name, attempt)
                );

                CREATE INDEX IF NOT EXISTS idx_productions_status_lease
                    ON productions(status, lease_expires_at);
                CREATE INDEX IF NOT EXISTS idx_stage_attempts_latest
                    ON production_stage_attempts(production_id, stage_name, attempt DESC);
                """
            )

    @staticmethod
    def _json(value: Any) -> str:
        try:
            return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("Production state values must be JSON-serializable.") from exc

    @staticmethod
    def _decode(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        item = dict(row)
        item["request"] = json.loads(item.pop("request_json"))
        error_json = item.pop("error_json")
        result_json = item.pop("result_json")
        item["error"] = json.loads(error_json) if error_json else None
        item["result"] = json.loads(result_json) if result_json else None
        item["request_hash"] = item.pop("request_sha256")
        return item

    def create(self, request: dict[str, Any], *, production_id: str | None = None, now: float | None = None) -> dict[str, Any]:
        if not isinstance(request, dict):
            raise TypeError("request must be a dictionary.")
        request_json = self._json(request)
        request_hash = hashlib.sha256(request_json.encode("utf-8")).hexdigest()
        identifier = production_id or str(uuid.uuid4())
        timestamp = time.time() if now is None else float(now)
        with self._connection() as connection:
            try:
                connection.execute(
                    """INSERT INTO productions
                    (production_id,status,request_json,request_sha256,created_at,updated_at)
                    VALUES (?, 'pending', ?, ?, ?, ?)""",
                    (identifier, request_json, request_hash, timestamp, timestamp),
                )
            except sqlite3.IntegrityError as exc:
                raise ProductionStateConflictError(f"Production already exists: {identifier}") from exc
        return self.get(identifier)

    def get(self, production_id: str) -> dict[str, Any]:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT * FROM productions WHERE production_id = ?", (production_id,)
            ).fetchone()
        decoded = self._decode(row)
        if decoded is None:
            raise ProductionNotFoundError(f"Production not found: {production_id}")
        return decoded

    def list_stage_attempts(self, production_id: str) -> list[dict[str, Any]]:
        self.get(production_id)
        with self._connection() as connection:
            rows = connection.execute(
                """SELECT stage_name,attempt,status,outputs_json,started_at,finished_at,error_json
                FROM production_stage_attempts WHERE production_id = ?
                ORDER BY started_at, stage_name, attempt""",
                (production_id,),
            ).fetchall()
        attempts = []
        for row in rows:
            item = dict(row)
            outputs_json = item.pop("outputs_json")
            error_json = item.pop("error_json")
            item["outputs"] = json.loads(outputs_json) if outputs_json else None
            item["error"] = json.loads(error_json) if error_json else None
            attempts.append(item)
        return attempts

    def claim(
        self,
        production_id: str,
        worker_id: str,
        *,
        lease_seconds: float = 60.0,
        now: float | None = None,
    ) -> dict[str, Any]:
        if not worker_id or lease_seconds <= 0:
            raise ValueError("worker_id and a positive lease_seconds are required.")
        timestamp = time.time() if now is None else float(now)
        expires = timestamp + float(lease_seconds)
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT status,lease_owner,lease_expires_at FROM productions WHERE production_id = ?",
                (production_id,),
            ).fetchone()
            if row is None:
                raise ProductionNotFoundError(f"Production not found: {production_id}")
            claimable = row["status"] in {"pending", "failed", "cancelled"}
            stale_running = row["status"] == "running" and (
                row["lease_expires_at"] is None or row["lease_expires_at"] <= timestamp
            )
            if not claimable and not stale_running:
                raise ProductionStateConflictError(
                    f"Production {production_id} cannot be claimed from state {row['status']}."
                )
            if stale_running:
                stale_error = self._json({"message": "Worker lease expired; stage attempt requires recovery."})
                connection.execute(
                    """UPDATE production_stage_attempts SET status='failed',error_json=?,finished_at=?
                    WHERE production_id=? AND status='running'""",
                    (stale_error, timestamp, production_id),
                )
            connection.execute(
                """UPDATE productions SET status='running', lease_owner=?, lease_expires_at=?,
                error_json=NULL, updated_at=? WHERE production_id=?""",
                (worker_id, expires, timestamp, production_id),
            )
        return self.get(production_id)

    def renew_lease(
        self,
        production_id: str,
        worker_id: str,
        *,
        lease_seconds: float = 60.0,
        now: float | None = None,
    ) -> dict[str, Any]:
        timestamp = time.time() if now is None else float(now)
        if lease_seconds <= 0:
            raise ValueError("lease_seconds must be positive.")
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT status,lease_owner,lease_expires_at FROM productions WHERE production_id=?",
                (production_id,),
            ).fetchone()
            self._require_live_lease(row, production_id, worker_id, timestamp)
            connection.execute(
                "UPDATE productions SET lease_expires_at=?,updated_at=? WHERE production_id=?",
                (timestamp + lease_seconds, timestamp, production_id),
            )
        return self.get(production_id)

    @staticmethod
    def _require_live_lease(row, production_id: str, worker_id: str, now: float) -> None:
        if row is None:
            raise ProductionNotFoundError(f"Production not found: {production_id}")
        if (
            row["status"] != "running"
            or row["lease_owner"] != worker_id
            or row["lease_expires_at"] is None
            or row["lease_expires_at"] <= now
        ):
            raise ProductionLeaseError(f"Worker {worker_id!r} does not hold a live lease for {production_id}.")

    def start_stage(
        self,
        production_id: str,
        worker_id: str,
        stage_name: str,
        *,
        now: float | None = None,
    ) -> dict[str, Any]:
        if not stage_name:
            raise ValueError("stage_name is required.")
        timestamp = time.time() if now is None else float(now)
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            production = connection.execute(
                "SELECT status,lease_owner,lease_expires_at FROM productions WHERE production_id=?",
                (production_id,),
            ).fetchone()
            self._require_live_lease(production, production_id, worker_id, timestamp)
            latest = connection.execute(
                """SELECT attempt,status FROM production_stage_attempts
                WHERE production_id=? AND stage_name=? ORDER BY attempt DESC LIMIT 1""",
                (production_id, stage_name),
            ).fetchone()
            if latest is not None and latest["status"] == "completed":
                raise ProductionStateConflictError(f"Stage {stage_name} is already completed.")
            attempt = 1 if latest is None else latest["attempt"] + 1
            connection.execute(
                """INSERT INTO production_stage_attempts
                (production_id,stage_name,attempt,status,started_at)
                VALUES (?,?,?,'running',?)""",
                (production_id, stage_name, attempt, timestamp),
            )
            connection.execute(
                "UPDATE productions SET current_stage=?,updated_at=? WHERE production_id=?",
                (stage_name, timestamp, production_id),
            )
        return {"production_id": production_id, "stage_name": stage_name, "attempt": attempt, "status": "running"}

    def complete_stage(
        self,
        production_id: str,
        worker_id: str,
        stage_name: str,
        attempt: int,
        outputs: dict[str, Any],
        *,
        now: float | None = None,
    ) -> dict[str, Any]:
        timestamp = time.time() if now is None else float(now)
        outputs_json = self._json(outputs)
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            production = connection.execute(
                "SELECT status,lease_owner,lease_expires_at FROM productions WHERE production_id=?",
                (production_id,),
            ).fetchone()
            self._require_live_lease(production, production_id, worker_id, timestamp)
            updated = connection.execute(
                """UPDATE production_stage_attempts SET status='completed',outputs_json=?,finished_at=?
                WHERE production_id=? AND stage_name=? AND attempt=? AND status='running'""",
                (outputs_json, timestamp, production_id, stage_name, attempt),
            )
            if updated.rowcount != 1:
                raise ProductionStateConflictError("Stage attempt is not running or does not exist.")
            connection.execute(
                "UPDATE productions SET updated_at=? WHERE production_id=?",
                (timestamp, production_id),
            )
        return {"production_id": production_id, "stage_name": stage_name, "attempt": attempt, "status": "completed", "outputs": outputs}

    def fail_stage(
        self,
        production_id: str,
        worker_id: str,
        stage_name: str,
        attempt: int,
        error: dict[str, Any],
        *,
        now: float | None = None,
    ) -> dict[str, Any]:
        timestamp = time.time() if now is None else float(now)
        error_json = self._json(error)
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            production = connection.execute(
                "SELECT status,lease_owner,lease_expires_at FROM productions WHERE production_id=?",
                (production_id,),
            ).fetchone()
            self._require_live_lease(production, production_id, worker_id, timestamp)
            updated = connection.execute(
                """UPDATE production_stage_attempts SET status='failed',error_json=?,finished_at=?
                WHERE production_id=? AND stage_name=? AND attempt=? AND status='running'""",
                (error_json, timestamp, production_id, stage_name, attempt),
            )
            if updated.rowcount != 1:
                raise ProductionStateConflictError("Stage attempt is not running or does not exist.")
            connection.execute(
                """UPDATE productions SET status='failed',error_json=?,lease_owner=NULL,
                lease_expires_at=NULL,updated_at=? WHERE production_id=?""",
                (error_json, timestamp, production_id),
            )
        return self.get(production_id)

    def finish(
        self,
        production_id: str,
        worker_id: str,
        result: dict[str, Any],
        *,
        now: float | None = None,
    ) -> dict[str, Any]:
        timestamp = time.time() if now is None else float(now)
        result_json = self._json(result)
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            production = connection.execute(
                "SELECT status,lease_owner,lease_expires_at FROM productions WHERE production_id=?",
                (production_id,),
            ).fetchone()
            self._require_live_lease(production, production_id, worker_id, timestamp)
            incomplete = connection.execute(
                "SELECT 1 FROM production_stage_attempts WHERE production_id=? AND status='running' LIMIT 1",
                (production_id,),
            ).fetchone()
            if incomplete is not None:
                raise ProductionStateConflictError("Cannot finish while a stage attempt is running.")
            connection.execute(
                """UPDATE productions SET status='completed',result_json=?,lease_owner=NULL,
                lease_expires_at=NULL,current_stage=NULL,updated_at=? WHERE production_id=?""",
                (result_json, timestamp, production_id),
            )
        return self.get(production_id)

    def list_runnable(
        self,
        *,
        now: float | None = None,
        limit: int = 100,
        exclude_ids: set[str] | None = None,
    ) -> list[str]:
        """Return runnable jobs, excluding IDs already active in this worker."""
        if limit < 1:
            raise ValueError("limit must be positive.")
        timestamp = time.time() if now is None else float(now)
        excluded = sorted(exclude_ids or ())
        exclusion_sql = ""
        parameters: list[Any] = [timestamp]
        if excluded:
            placeholders = ",".join("?" for _ in excluded)
            exclusion_sql = f" AND production_id NOT IN ({placeholders})"
            parameters.extend(excluded)
        parameters.append(int(limit))
        with self._connection() as connection:
            rows = connection.execute(
                """SELECT production_id FROM productions
                WHERE (status='pending'
                   OR (status='running' AND (lease_expires_at IS NULL OR lease_expires_at <= ?)))"""
                + exclusion_sql
                + " ORDER BY created_at, production_id LIMIT ?",
                parameters,
            ).fetchall()
        return [row["production_id"] for row in rows]

    def requeue(self, production_id: str, *, now: float | None = None) -> dict[str, Any]:
        """Explicitly enqueue a failed job; active leases and terminal jobs are rejected."""
        timestamp = time.time() if now is None else float(now)
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT status,lease_expires_at FROM productions WHERE production_id=?",
                (production_id,),
            ).fetchone()
            if row is None:
                raise ProductionNotFoundError(f"Production not found: {production_id}")
            if row["status"] == "running" and row["lease_expires_at"] is not None and row["lease_expires_at"] > timestamp:
                raise ProductionStateConflictError("Production still has an active worker lease.")
            if row["status"] not in {"failed", "pending", "running"}:
                raise ProductionStateConflictError(f"Cannot enqueue a {row['status']} production.")
            # Keep an expired job in "running" so claim() can atomically mark
            # abandoned stage attempts failed before taking the new lease.
            if row["status"] == "failed":
                connection.execute(
                    """UPDATE productions SET status='pending',lease_owner=NULL,lease_expires_at=NULL,
                    error_json=NULL,updated_at=? WHERE production_id=?""",
                    (timestamp, production_id),
                )
        return self.get(production_id)

    def cancel(
        self,
        production_id: str,
        worker_id: str,
        *,
        now: float | None = None,
    ) -> dict[str, Any]:
        timestamp = time.time() if now is None else float(now)
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            production = connection.execute(
                "SELECT status,lease_owner,lease_expires_at FROM productions WHERE production_id=?",
                (production_id,),
            ).fetchone()
            self._require_live_lease(production, production_id, worker_id, timestamp)
            connection.execute(
                """UPDATE production_stage_attempts SET status='cancelled',finished_at=?
                WHERE production_id=? AND status='running'""",
                (timestamp, production_id),
            )
            connection.execute(
                """UPDATE productions SET status='cancelled',lease_owner=NULL,lease_expires_at=NULL,
                updated_at=? WHERE production_id=?""",
                (timestamp, production_id),
            )
        return self.get(production_id)

"""Deterministic recovery planning for persisted production stage checkpoints."""
from __future__ import annotations

import hashlib
from pathlib import Path, PurePosixPath
from typing import Any


def validate_checkpoint_outputs(outputs: dict[str, Any], media_root: str | Path) -> tuple[bool, list[str]]:
    """Validate every declared artifact before a completed stage can be reused.

    Artifacts use media-root-relative POSIX paths and require an exact byte size
    and SHA-256 digest. Symlinks and paths escaping the media root are rejected.
    Stages with no file artifacts (for example, a JSON-only planning stage) may
    omit the `artifacts` key or provide an empty list.
    """
    if not isinstance(outputs, dict):
        return False, ["checkpoint outputs are not an object"]
    artifacts = outputs.get("artifacts", [])
    if not isinstance(artifacts, list):
        return False, ["artifact manifest is not a list"]

    root = Path(media_root).resolve()
    failures: list[str] = []
    for index, artifact in enumerate(artifacts):
        prefix = f"artifact[{index}]"
        if not isinstance(artifact, dict):
            failures.append(f"{prefix} is not an object")
            continue
        relative = artifact.get("path")
        digest = artifact.get("sha256")
        expected_size = artifact.get("size_bytes")
        if not isinstance(relative, str) or not relative or "\x00" in relative or "\\" in relative:
            failures.append(f"{prefix} has an invalid relative path")
            continue
        posix_path = PurePosixPath(relative)
        if posix_path.is_absolute() or any(part in {"", ".", ".."} for part in posix_path.parts):
            failures.append(f"{prefix} path is not a safe relative path")
            continue
        if not isinstance(digest, str) or len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest.lower()):
            failures.append(f"{prefix} has an invalid SHA-256 digest")
            continue
        if isinstance(expected_size, bool) or not isinstance(expected_size, int) or expected_size < 0:
            failures.append(f"{prefix} has an invalid byte size")
            continue

        candidate = root.joinpath(*posix_path.parts)
        try:
            # Reject symlinks in every component, even when their target stays
            # within the media root, so ownership cannot change after validation.
            current = root
            has_symlink = False
            for part in posix_path.parts:
                current = current / part
                if current.is_symlink():
                    has_symlink = True
                    break
            if has_symlink:
                failures.append(f"{prefix} resolves through a symlink")
                continue
            resolved = candidate.resolve(strict=True)
            if not resolved.is_relative_to(root) or not resolved.is_file():
                failures.append(f"{prefix} is missing or outside the media root")
                continue
            if resolved.stat().st_size != expected_size:
                failures.append(f"{prefix} byte size does not match")
                continue
            hasher = hashlib.sha256()
            with resolved.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    hasher.update(chunk)
            if hasher.hexdigest() != digest.lower():
                failures.append(f"{prefix} SHA-256 does not match")
        except OSError:
            failures.append(f"{prefix} is missing or unreadable")
    return not failures, failures


def plan_production_recovery(
    stage_order: list[str],
    stage_attempts: list[dict[str, Any]],
    media_root: str | Path,
) -> dict[str, Any]:
    """Return the first stage to execute and only the safe earlier checkpoints.

    Once a checkpoint is missing, corrupt, or not completed, that stage and all
    downstream stages are excluded from reuse because their outputs may depend
    on the invalidated stage.
    """
    if not stage_order or any(not isinstance(name, str) or not name for name in stage_order):
        raise ValueError("stage_order must contain non-empty stage names.")
    if len(set(stage_order)) != len(stage_order):
        raise ValueError("stage_order must not contain duplicate names.")

    latest: dict[str, dict[str, Any]] = {}
    for attempt in stage_attempts:
        if not isinstance(attempt, dict):
            continue
        name = attempt.get("stage_name")
        if name not in stage_order:
            continue
        previous = latest.get(name)
        if previous is None or int(attempt.get("attempt", 0)) > int(previous.get("attempt", 0)):
            latest[name] = attempt

    reusable: dict[str, dict[str, Any]] = {}
    invalidated: list[str] = []
    next_stage: str | None = None
    for index, stage_name in enumerate(stage_order):
        attempt = latest.get(stage_name)
        if attempt is None or attempt.get("status") != "completed":
            next_stage = stage_name
            invalidated = stage_order[index:]
            break
        outputs = attempt.get("outputs")
        valid, _failures = validate_checkpoint_outputs(outputs or {}, media_root)
        if not valid:
            next_stage = stage_name
            invalidated = stage_order[index:]
            break
        reusable[stage_name] = outputs or {}

    return {
        "next_stage": next_stage,
        "reusable_checkpoints": reusable,
        "invalidated_stages": invalidated,
        "complete": next_stage is None,
    }

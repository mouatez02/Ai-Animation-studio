"""Stable stage contracts and artifact manifests for durable episode production."""
from __future__ import annotations

import hashlib
from pathlib import Path, PurePosixPath
from typing import Any


CHECKPOINT_SCHEMA_VERSION = 1

# Keep this sequence aligned with produce_episode(). A stage may be reused only
# when its persisted payload validates and every declared media artifact exists.
EPISODE_PRODUCTION_STAGES = (
    "episode_planning",
    "plan_preflight",
    "visual_asset_generation",
    "visual_asset_preflight",
    "audio_generation",
    "shot_rendering",
    "final_assembly",
    "final_quality_control",
)


def _to_json_value(value: Any) -> Any:
    """Convert Pydantic models and nested containers to strict JSON values."""
    if hasattr(value, "model_dump") and callable(value.model_dump):
        return _to_json_value(value.model_dump(mode="json"))
    if isinstance(value, dict):
        return {str(key): _to_json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_json_value(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise TypeError(f"Unsupported checkpoint value: {type(value).__name__}")


def _collect_media_urls(value: Any, found: set[str]) -> None:
    if isinstance(value, dict):
        for item in value.values():
            _collect_media_urls(item, found)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _collect_media_urls(item, found)
    elif isinstance(value, str) and value.startswith("/media/"):
        found.add(value)


def build_artifact_manifest(payload: Any, media_root: str | Path) -> list[dict[str, Any]]:
    """Hash every local /media URL embedded in a stage payload.

    URLs map to paths relative to media_root (for example /media/renders/a.mp4
    maps to renders/a.mp4). Missing, symlinked, traversal and non-file outputs
    fail checkpoint creation rather than producing an unsafe reusable record.
    """
    urls: set[str] = set()
    _collect_media_urls(payload, urls)
    root = Path(media_root).resolve()
    artifacts: list[dict[str, Any]] = []
    for url in sorted(urls):
        if "?" in url or "#" in url or "\\" in url or "\x00" in url:
            raise ValueError(f"Unsafe media URL in checkpoint: {url!r}")
        relative_text = url.removeprefix("/media/")
        relative = PurePosixPath(relative_text)
        if (
            not relative_text
            or relative.is_absolute()
            or any(part in {"", ".", ".."} for part in relative.parts)
        ):
            raise ValueError(f"Unsafe media URL in checkpoint: {url!r}")
        candidate = root.joinpath(*relative.parts)
        current = root
        for part in relative.parts:
            current = current / part
            if current.is_symlink():
                raise ValueError(f"Checkpoint artifact resolves through a symlink: {url}")
        resolved = candidate.resolve(strict=True)
        if not resolved.is_relative_to(root) or not resolved.is_file():
            raise ValueError(f"Checkpoint artifact is missing or outside media root: {url}")
        digest = hashlib.sha256()
        with resolved.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        artifacts.append({
            "path": relative.as_posix(),
            "size_bytes": resolved.stat().st_size,
            "sha256": digest.hexdigest(),
        })
    return artifacts


def make_stage_checkpoint(stage_name: str, value: Any, media_root: str | Path) -> dict[str, Any]:
    """Build a versioned JSON-safe checkpoint plus integrity manifests."""
    if stage_name not in EPISODE_PRODUCTION_STAGES:
        raise ValueError(f"Unknown episode production stage: {stage_name}")
    payload = _to_json_value(value)
    return {
        "schema_version": CHECKPOINT_SCHEMA_VERSION,
        "stage": stage_name,
        "payload": payload,
        "artifacts": build_artifact_manifest(payload, media_root),
    }


def read_stage_checkpoint(
    stage_name: str,
    checkpoint: dict[str, Any],
    media_root: str | Path,
) -> dict[str, Any]:
    """Validate stage identity/version and all file artifacts before reuse."""
    if not isinstance(checkpoint, dict):
        raise ValueError("Stage checkpoint must be an object.")
    if checkpoint.get("schema_version") != CHECKPOINT_SCHEMA_VERSION:
        raise ValueError("Unsupported stage checkpoint schema version.")
    if checkpoint.get("stage") != stage_name or stage_name not in EPISODE_PRODUCTION_STAGES:
        raise ValueError("Stage checkpoint identity does not match the requested stage.")
    payload = checkpoint.get("payload")
    if not isinstance(payload, (dict, list)):
        raise ValueError("Stage checkpoint payload must be an object or array.")
    from app.services.production_recovery import validate_checkpoint_outputs

    valid, failures = validate_checkpoint_outputs(
        {"artifacts": checkpoint.get("artifacts", [])},
        media_root,
    )
    if not valid:
        raise ValueError("Stage checkpoint artifacts are invalid: " + "; ".join(failures))
    return payload

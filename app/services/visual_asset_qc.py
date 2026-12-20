"""Pre-render integrity checks for episode visual assets (not visual identity recognition)."""
import re

from PIL import Image

from app.core.config import get_settings


def _slug(value: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")[:64] or "asset"


def inspect_episode_visual_assets(plan, assets, character_cutouts: dict[str, str]) -> dict:
    asset_dir = (get_settings().media_dir / "assets").resolve()
    generated = {item.asset_id: item for item in assets.generated_assets}
    checks = []
    failures = []

    def inspect_file(asset_id: str, filename: str, require_alpha: bool) -> dict:
        if (
            not filename
            or "/" in filename
            or "\\" in filename
            or not re.fullmatch(r"[A-Za-z0-9_.-]+\\.png", filename, re.IGNORECASE)
        ):
            raise ValueError("unsafe or unsupported asset filename")
        path = (asset_dir / filename).resolve()
        if path.parent != asset_dir or not path.is_file():
            raise ValueError("asset file is missing")
        with Image.open(path) as source:
            source.verify()
        with Image.open(path) as source:
            image = source.convert("RGBA")
            width, height = image.size
            if width < 64 or height < 64:
                raise ValueError(f"image is too small ({width}x{height})")
            alpha = image.getchannel("A")
            bbox = alpha.getbbox()
            if bbox is None:
                raise ValueError("image has an empty alpha channel")
            transparent = alpha.getextrema()[0] < 255
            if require_alpha and not transparent:
                raise ValueError("character cutout has no transparent background")
            if not require_alpha and transparent and (bbox[2] - bbox[0]) * (bbox[3] - bbox[1]) < width * height * 0.02:
                raise ValueError("image has almost no visible content")
            return {"asset_id": asset_id, "width": width, "height": height, "transparent": transparent}

    def add_file_check(asset_id: str, kind: str, filename: str, require_alpha: bool) -> None:
        try:
            details = inspect_file(asset_id, filename, require_alpha)
            checks.append({"asset_id": asset_id, "kind": kind, "passed": True, **details})
        except (OSError, ValueError) as exc:
            failures.append(f"{asset_id} ({kind}): {exc}")
            checks.append({"asset_id": asset_id, "kind": kind, "passed": False, "details": str(exc)})

    required_characters = {
        f"character-{_slug(character_id)}"
        for shot in plan.shots
        for character_id in shot.character_ids
    }
    for asset_id in sorted(required_characters):
        asset = generated.get(asset_id)
        if asset is None or asset.kind != "character":
            failures.append(f"{asset_id}: generated character reference is missing")
            checks.append({
                "asset_id": asset_id,
                "kind": "character_reference",
                "passed": False,
                "details": "generated character reference is missing",
            })
            continue
        add_file_check(asset_id, "character_reference", asset.file_url.rsplit("/", 1)[-1], False)
        cutout_name = character_cutouts.get(asset_id)
        if not cutout_name:
            failures.append(f"{asset_id}: transparent character cutout is missing")
            checks.append({
                "asset_id": asset_id,
                "kind": "character_cutout",
                "passed": False,
                "details": "transparent character cutout is missing",
            })
        else:
            add_file_check(asset_id, "character_cutout", cutout_name, True)

    required_locations = {
        f"location-{_slug(shot.location.strip() or 'Unspecified story location')}"
        for shot in plan.shots
    }
    for asset_id in sorted(required_locations):
        asset = generated.get(asset_id)
        if asset is None or asset.kind != "location":
            failures.append(f"{asset_id}: generated location reference is missing")
            checks.append({
                "asset_id": asset_id,
                "kind": "location_reference",
                "passed": False,
                "details": "generated location reference is missing",
            })
        else:
            add_file_check(asset_id, "location", asset.file_url.rsplit("/", 1)[-1], False)

    return {
        "passed": not failures,
        "checked_count": len(checks),
        "checks": checks,
        "failures": failures,
        "scope": (
            "Validates generated character references, transparent cutouts, location images, "
            "dimensions, file integrity, and required references. It does not compare visual "
            "identity or artistic quality."
        ),
    }

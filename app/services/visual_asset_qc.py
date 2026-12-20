"""Pre-render integrity checks for episode visual assets (not visual identity recognition)."""
from pathlib import Path
import re

from PIL import Image

from app.core.config import get_settings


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
                raise ValueError("background image has almost no visible content")
            return {"asset_id": asset_id, "width": width, "height": height, "transparent": transparent}

    for asset in assets.generated_assets:
        if asset.kind == "location":
            try:
                details = inspect_file(asset.asset_id, asset.file_url.rsplit("/", 1)[-1], False)
                checks.append({"asset_id": asset.asset_id, "kind": "location", "passed": True, **details})
            except (OSError, ValueError) as exc:
                failures.append(f"{asset.asset_id}: {exc}")
                checks.append({"asset_id": asset.asset_id, "kind": "location", "passed": False, "details": str(exc)})

    required_characters = {
        f"character-{re.sub(r'[^a-zA-Z0-9]+', '-', character.id.strip().lower()).strip('-')[:64] or 'asset'}"
        for shot in plan.shots for character_id in shot.character_ids
        for character in plan.characters if character.id == character_id
    }
    for asset_id in sorted(required_characters):
        asset = generated.get(asset_id)
        cutout_name = character_cutouts.get(asset_id)
        try:
            if asset is None:
                raise ValueError("generated character reference is missing")
            if not cutout_name:
                raise ValueError("transparent character cutout is missing")
            details = inspect_file(asset_id, cutout_name, True)
            checks.append({"asset_id": asset_id, "kind": "character_cutout", "passed": True, **details})
        except (OSError, ValueError) as exc:
            failures.append(f"{asset_id}: {exc}")
            checks.append({"asset_id": asset_id, "kind": "character_cutout", "passed": False, "details": str(exc)})

    required_locations = {
        f"location-{re.sub(r'[^a-zA-Z0-9]+', '-', shot.location.strip().lower()).strip('-')[:64] or 'asset'}"
        for shot in plan.shots
    }
    for asset_id in sorted(required_locations):
        if asset_id not in generated:
            failures.append(f"{asset_id}: generated location reference is missing")
            checks.append({"asset_id": asset_id, "kind": "location_reference", "passed": False, "details": "generated location reference is missing"})

    return {
        "passed": not failures,
        "checked_count": len(checks),
        "checks": checks,
        "failures": failures,
        "scope": "File integrity, dimensions, alpha-channel occupancy, and required asset references; does not compare character identity or artistic quality.",
    }

"""Geometry checks for staged character placements before shot rendering."""
from PIL import Image

from app.core.config import get_settings


def inspect_shot_composition(plan, character_cutouts, width=1280, height=720):
    asset_dir = (get_settings().media_dir / "assets").resolve()
    failures = []
    warnings = []
    checked = 0

    for shot in plan.shots:
        ids = list(dict.fromkeys(shot.character_ids))
        acting = {cue.character_id: cue for cue in shot.acting_cues}
        boxes = []
        for index, character_id in enumerate(ids):
            asset_id = "character-" + "".join(
                char.lower() if char.isalnum() else "-" for char in character_id
            ).strip("-")
            filename = character_cutouts.get(asset_id)
            if not filename:
                failures.append(f"{shot.id}/{character_id}: character cutout is missing")
                continue
            if "/" in filename or "\\\\" in filename:
                failures.append(f"{shot.id}/{character_id}: unsafe character cutout filename")
                continue
            path = (asset_dir / filename).resolve()
            if path.parent != asset_dir or not path.is_file():
                failures.append(f"{shot.id}/{character_id}: character cutout file is missing or unsafe")
                continue
            try:
                with Image.open(path) as source:
                    image = source.convert("RGBA")
                    bbox = image.getchannel("A").getbbox()
                    if bbox is None:
                        failures.append(f"{shot.id}/{character_id}: character cutout is fully transparent")
                        continue
                    cue = acting.get(character_id)
                    if cue is None:
                        x = (index - (len(ids) - 1) / 2) * 300
                        y = 100
                        scale = 0.75 if len(ids) > 1 else 0.9
                    else:
                        x = cue.x * width * 0.42
                        y = cue.y * height * 0.42
                        scale = cue.scale
                    left = width / 2 + x + bbox[0] * scale - image.width * scale / 2
                    top = height / 2 + y + bbox[1] * scale - image.height * scale / 2
                    right = left + (bbox[2] - bbox[0]) * scale
                    bottom = top + (bbox[3] - bbox[1]) * scale
                    box_width = max(1.0, right - left)
                    box_height = max(1.0, bottom - top)
                    visible_width = max(0.0, min(right, width) - max(left, 0.0))
                    visible_height = max(0.0, min(bottom, height) - max(top, 0.0))
                    clipped = 1.0 - (visible_width * visible_height) / (box_width * box_height)
                    checked += 1
                    if clipped > 0.35:
                        failures.append(
                            f"{shot.id}/{character_id}: severely clipped by frame ({clipped:.0%})"
                        )
                    elif clipped > 0.10:
                        warnings.append(
                            f"{shot.id}/{character_id}: possible frame clipping ({clipped:.0%})"
                        )
                    boxes.append((character_id, left, top, right, bottom))
            except (OSError, ValueError):
                failures.append(f"{shot.id}/{character_id}: character cutout is not a readable image")

        for i, first in enumerate(boxes):
            for second in boxes[i + 1:]:
                overlap_w = max(0.0, min(first[3], second[3]) - max(first[1], second[1]))
                overlap_h = max(0.0, min(first[4], second[4]) - max(first[2], second[2]))
                overlap = overlap_w * overlap_h
                area_a = max(1.0, (first[3] - first[1]) * (first[4] - first[2]))
                area_b = max(1.0, (second[3] - second[1]) * (second[4] - second[2]))
                if overlap / min(area_a, area_b) > 0.65:
                    warnings.append(
                        f"{shot.id}: {first[0]} and {second[0]} overlap heavily; review staging"
                    )

    return {
        "passed": not failures,
        "checked_placements": checked,
        "failures": failures,
        "warnings": warnings,
        "scope": "Checks required cutout availability and estimates alpha-bounds after staging and scale; overlap is advisory because intentional interaction may overlap.",
    }

"""Optional local background removal using rembg."""
from io import BytesIO
from pathlib import Path
import re
import uuid

from PIL import Image

from app.core.config import get_settings
from app.services.media_storage import persist_media_assets


def remove_image_background(image_name: str) -> dict:
    if (
        not image_name
        or image_name in {".", ".."}
        or "/" in image_name
        or "\\" in image_name
        or not re.fullmatch(r"[A-Za-z0-9_.-]+\.(png|jpg|jpeg|webp)", image_name, re.IGNORECASE)
    ):
        raise ValueError("image_name must be a supported image filename inside media/assets.")

    asset_dir = (get_settings().media_dir / "assets").resolve()
    source_path = (asset_dir / image_name).resolve()
    if source_path.parent != asset_dir or not source_path.is_file():
        raise ValueError(f"Source image not found inside assets: {image_name}")

    try:
        from rembg import remove
    except ImportError as exc:
        raise RuntimeError(
            "Local background removal is optional. Install it with: pip install rembg[cpu]"
        ) from exc

    try:
        source_bytes = source_path.read_bytes()
        result = remove(source_bytes)
        with Image.open(BytesIO(result)) as source:
            image = source.convert("RGBA").copy()
    except Exception as exc:
        raise RuntimeError(f"Background removal failed: {exc}") from exc

    if image.width * image.height > 40_000_000:
        raise ValueError("Processed image exceeds the 40 megapixel safety limit.")

    alpha = image.getchannel("A")
    if alpha.getextrema() == (255, 255):
        raise RuntimeError("Background removal returned an opaque image; no transparent subject was produced.")

    token = uuid.uuid4().hex[:10]
    stem = re.sub(r"[^A-Za-z0-9_-]+", "-", Path(image_name).stem)[:48] or "subject"
    filename = f"{stem}-cutout-{token}.png"
    preview_name = f"{stem}-cutout-{token}-preview.png"
    preview = image.copy()
    preview.thumbnail((512, 512), Image.Resampling.LANCZOS)
    payloads = {}
    for name, prepared in ((filename, image), (preview_name, preview)):
        buffer = BytesIO()
        prepared.save(buffer, format="PNG", optimize=True)
        payloads[name] = buffer.getvalue()
    persist_media_assets(asset_dir, payloads)

    return {
        "source_image": image_name,
        "file_url": f"/media/assets/{filename}",
        "preview_url": f"/media/assets/{preview_name}",
        "width": image.width,
        "height": image.height,
        "has_transparency": True,
        "background_removed": True,
        "provider": "rembg-local",
    }

"""Safe local preparation for generated or user-supplied visual assets."""
from io import BytesIO
import re
import uuid

from PIL import Image, ImageOps
from app.core.config import get_settings
from app.services.media_storage import persist_media_assets

MAX_IMAGE_BYTES = 20 * 1024 * 1024
ALLOWED_FORMATS = {"PNG", "JPEG", "WEBP"}


def _safe_name(value: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9_-]+", "-", value).strip("-_").lower()
    return value[:64] or "asset"


def prepare_image_asset(data: bytes, asset_id: str) -> dict:
    if not data:
        raise ValueError("Uploaded image is empty.")
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("Image exceeds the 20 MB upload limit.")
    try:
        with Image.open(BytesIO(data)) as source:
            if source.format not in ALLOWED_FORMATS:
                raise ValueError("Only PNG, JPEG and WEBP images are supported.")
            if source.width * source.height > 40_000_000:
                raise ValueError("Image dimensions exceed the 40 megapixel safety limit.")
            source.load()
            image = ImageOps.exif_transpose(source).convert("RGBA")
    except (OSError, Image.DecompressionBombError) as exc:
        raise ValueError("The uploaded file is not a valid supported image.") from exc

    # Trim only existing transparent padding. Do not pretend this removes a
    # photographed or generated opaque background.
    alpha = image.getchannel("A")
    bbox = alpha.getbbox()
    if bbox:
        image = image.crop(bbox)

    safe_id = _safe_name(asset_id)
    unique = uuid.uuid4().hex[:10]
    out_dir = get_settings().media_dir / "assets"
    out_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{safe_id}-{unique}.png"
    output = out_dir / filename
    preview = image.copy()
    preview.thumbnail((512, 512), Image.Resampling.LANCZOS)
    preview_name = f"{safe_id}-{unique}-preview.png"
    payloads = {}
    for name, prepared in ((filename, image), (preview_name, preview)):
        buffer = BytesIO()
        prepared.save(buffer, format="PNG", optimize=True)
        payloads[name] = buffer.getvalue()
    persist_media_assets(out_dir, payloads)

    return {
        "asset_id": safe_id,
        "file_url": f"/media/assets/{filename}",
        "preview_url": f"/media/assets/{preview_name}",
        "width": image.width,
        "height": image.height,
        "has_transparency": image.getchannel("A").getextrema()[0] < 255,
        "background_removed": False,
        "processing_notes": [
            "EXIF orientation normalized.",
            "Converted to RGBA PNG.",
            "Transparent outer padding trimmed when present.",
            "Opaque background removal was not performed.",
        ],
    }

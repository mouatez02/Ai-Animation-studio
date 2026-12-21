"""Create consistent transparent six-shape mouth assets with Pillow."""
import re
from io import BytesIO

from PIL import Image, ImageDraw

from app.core.config import get_settings
from app.models.viseme_assets import VisemeAssetRequest, CharacterLipSyncRequest
from app.models.lip_sync import AlignedSpeechLipSyncRequest
from app.services.lip_sync import synthesize_aligned_visemes
from app.services.media_storage import persist_media_assets


def _hex(value: str) -> tuple[int, int, int, int]:
    return tuple(int(value[index:index + 2], 16) for index in (1, 3, 5)) + (255,)


def _mouth_art(request: VisemeAssetRequest, viseme: str) -> Image.Image:
    width, height = request.width, request.height
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    cy = height // 2
    scale = min(width / 256, height / 128)
    line = max(1, round(request.outline_width * scale * (0.55 if request.style == "simple_cartoon" else 1.0)))
    outline = _hex(request.outline_color)
    dark = _hex(request.mouth_color)
    teeth = _hex(request.teeth_color)
    tongue = _hex(request.tongue_color)

    def ellipse(bounds, fill, stroke=outline, stroke_width=line):
        draw.ellipse(tuple(round(v * scale) for v in bounds), fill=fill, outline=stroke, width=stroke_width)

    def polygon(points, fill, stroke=outline):
        draw.polygon([(round(x * scale), round(y * scale)) for x, y in points], fill=fill)
        if stroke:
            draw.line([(round(x * scale), round(y * scale)) for x, y in points + [points[0]]], fill=stroke, width=line, joint="curve")

    if viseme == "rest":
        draw.arc((round(72 * scale), round(47 * scale), round(184 * scale), round(83 * scale)), 15, 165, fill=outline, width=line)
    elif viseme == "closed":
        draw.line((round(70 * scale), cy, round(186 * scale), cy), fill=outline, width=line + 2)
        draw.arc((round(78 * scale), round(48 * scale), round(178 * scale), round(86 * scale)), 15, 165, fill=request.tongue_color and _hex(request.tongue_color), width=max(1, line // 2))
    elif viseme == "wide":
        ellipse((42, 42, 214, 86), dark)
        draw.arc((round(52 * scale), round(48 * scale), round(204 * scale), round(83 * scale)), 190, 350, fill=teeth, width=max(2, round(8 * scale)))
    elif viseme == "round":
        ellipse((87, 20, 169, 108), dark)
        ellipse((105, 34, 151, 94), tongue, stroke=None, stroke_width=0)
    elif viseme == "teeth":
        ellipse((55, 35, 201, 96), dark)
        draw.rounded_rectangle((round(70 * scale), round(42 * scale), round(186 * scale), round(66 * scale)), radius=max(2, round(7 * scale)), fill=teeth, outline=outline, width=max(1, line // 2))
    else:  # open
        ellipse((62, 18, 194, 110), dark)
        ellipse((83, 70, 173, 101), tongue, stroke=None, stroke_width=0)

    return image


def generate_viseme_assets(request: VisemeAssetRequest) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", request.character_id):
        raise ValueError("character_id must contain only letters, numbers, underscores or hyphens.")
    output_dir = (get_settings().media_dir / "assets").resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    assets = []
    payloads = {}
    for viseme in ("rest", "open", "wide", "round", "closed", "teeth"):
        image = _mouth_art(request, viseme)
        filename = f"{request.character_id}-mouth-{viseme}.png"
        destination = (output_dir / filename).resolve()
        if destination.parent != output_dir:
            raise ValueError("Generated asset path is outside media/assets.")
        buffer = BytesIO()
        image.save(buffer, format="PNG", optimize=True)
        payloads[filename] = buffer.getvalue()
        assets.append({
            "viseme": viseme,
            "image_name": filename,
            "file_url": f"/media/assets/{filename}",
            "width": image.width,
            "height": image.height,
        })
    persist_media_assets(output_dir, payloads)
    return {
        "character_id": request.character_id,
        "style": request.style,
        "assets": assets,
        "count": len(assets),
        "note": "Procedural transparent mouth overlays are generic shapes; adjust placement and artwork to match the character's face before production use.",
    }


async def create_character_lip_sync(request: CharacterLipSyncRequest) -> dict:
    """Generate the character's six mouth assets, then synthesize aligned speech."""
    assets = generate_viseme_assets(request)
    viseme_images = {item["viseme"]: item["image_name"] for item in assets["assets"]}
    aligned_request = AlignedSpeechLipSyncRequest(
        text=request.text,
        voice_id=request.voice_id,
        model_id=request.model_id,
        output_format=request.output_format,
        viseme_images=viseme_images,
        x=request.x,
        y=request.y,
        z_index=request.z_index,
        start_offset_seconds=request.start_offset_seconds,
    )
    speech = await synthesize_aligned_visemes(aligned_request)
    return {
        "character_id": request.character_id,
        **speech,
        "viseme_assets": assets["assets"],
        "note": speech["note"] + " Mouth artwork was generated procedurally for this character; inspect its placement and style before final rendering.",
    }

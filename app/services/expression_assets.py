"""Draw transparent reusable eye and eyebrow overlays for cartoon expressions."""
from pathlib import Path

from PIL import Image, ImageDraw

from app.core.config import get_settings
from app.models.expression_assets import ExpressionAssetRequest


def _rgb(value: str) -> tuple[int, int, int, int]:
    return tuple(int(value[index:index + 2], 16) for index in (1, 3, 5)) + (255,)


def _scaled(points, scale):
    return [(round(x * scale), round(y * scale)) for x, y in points]


def draw_expression_overlay(request: ExpressionAssetRequest) -> Image.Image:
    width, height = request.width, request.height
    scale = min(width / 256, height / 128)
    line = max(1, round(request.outline_width * scale))
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    outline = _rgb(request.outline_color)
    eye = _rgb(request.eye_color)
    pupil = _rgb(request.pupil_color)
    brow = _rgb(request.brow_color)

    left_eye = (48, 48, 112, 94)
    right_eye = (144, 48, 208, 94)
    if request.expression in {"surprised", "afraid"}:
        left_eye = (48, 34, 112, 100)
        right_eye = (144, 34, 208, 100)

    if request.expression == "happy":
        for bounds in (left_eye, right_eye):
            x1, y1, x2, y2 = [round(v * scale) for v in bounds]
            draw.arc((x1, y1 + round(8 * scale), x2, y2), 190, 350, fill=outline, width=line + 2)
        draw.line(_scaled([(54, 35), (78, 28), (104, 34)], scale), fill=brow, width=line, joint="curve")
        draw.line(_scaled([(152, 34), (178, 28), (202, 35)], scale), fill=brow, width=line, joint="curve")
    else:
        for bounds in (left_eye, right_eye):
            draw.ellipse(tuple(round(v * scale) for v in bounds), fill=eye, outline=outline, width=line)
        pupil_radius = round((10 if request.expression not in {"surprised", "afraid"} else 12) * scale)
        pupil_centers = [(80, 72), (176, 72)]
        if request.expression == "curious":
            pupil_centers[1] = (181, 68)
        for cx, cy in pupil_centers:
            cx, cy = round(cx * scale), round(cy * scale)
            draw.ellipse((cx - pupil_radius, cy - pupil_radius, cx + pupil_radius, cy + pupil_radius), fill=pupil)

        if request.expression == "angry":
            brows = [[(48, 30), (78, 42), (112, 48)], [(144, 48), (178, 42), (208, 30)]]
        elif request.expression == "sad":
            brows = [[(50, 43), (78, 25), (110, 34)], [(146, 34), (178, 25), (206, 43)]]
        elif request.expression == "surprised":
            brows = [[(48, 18), (80, 10), (112, 18)], [(144, 18), (176, 10), (208, 18)]]
        elif request.expression == "afraid":
            brows = [[(48, 22), (80, 12), (112, 24)], [(144, 24), (176, 12), (208, 22)]]
        elif request.expression == "curious":
            brows = [[(50, 31), (80, 25), (110, 31)], [(146, 17), (178, 10), (206, 18)]]
        else:
            brows = [[(50, 30), (80, 25), (110, 30)], [(146, 30), (176, 25), (206, 30)]]
        for points in brows:
            draw.line(_scaled(points, scale), fill=brow, width=line + 1, joint="curve")

    return image


def generate_expression_asset(request: ExpressionAssetRequest) -> dict:
    image = draw_expression_overlay(request)
    output_dir = (get_settings().media_dir / "assets").resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{request.character_id}-face-{request.expression}.png"
    destination = (output_dir / filename).resolve()
    if destination.parent != output_dir:
        raise ValueError("Generated expression asset path is outside media/assets.")
    image.save(destination, format="PNG", optimize=True)
    return {
        "character_id": request.character_id,
        "expression": request.expression,
        "image_name": filename,
        "file_url": f"/media/assets/{filename}",
        "width": image.width,
        "height": image.height,
        "transparent": image.getchannel("A").getextrema()[0] == 0,
    }

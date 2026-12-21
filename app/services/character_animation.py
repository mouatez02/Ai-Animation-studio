"""Render articulated 2D characters and timed transparent facial overlays."""
import math
import shutil
import subprocess
import uuid

from PIL import Image

from app.core.config import get_settings
from app.models.character_animation import LayeredCharacterRequest
from app.services.vertical_layout import (
    NormalizedRect,
    VerticalSafeArea,
    validate_portrait_composition,
)



def _sample_keyframes(keyframes, time_value):
    if time_value <= keyframes[0].time:
        frame = keyframes[0]
        return frame.x, frame.y, frame.rotation, frame.scale
    if time_value >= keyframes[-1].time:
        frame = keyframes[-1]
        return frame.x, frame.y, frame.rotation, frame.scale
    for left, right in zip(keyframes, keyframes[1:]):
        if left.time <= time_value <= right.time:
            ratio = (time_value - left.time) / (right.time - left.time)
            if right.easing == "ease_in_out":
                ratio = ratio * ratio * (3 - 2 * ratio)
            return tuple(
                getattr(left, field) + (getattr(right, field) - getattr(left, field)) * ratio
                for field in ("x", "y", "rotation", "scale")
            )
    raise ValueError("Could not interpolate layer keyframes.")


def _apply_motion_preset(layer, values, time_value):
    x, y, rotation, scale = values
    strength = layer.motion_strength
    motion_time = time_value * layer.motion_speed
    phase = layer.motion_phase
    if layer.motion_preset == "wave":
        rotation += math.sin(2 * math.pi * 1.5 * motion_time + phase) * 28 * strength
    elif layer.motion_preset == "walk":
        gait = 2 * math.pi * 1.8 * motion_time + phase
        rotation += math.sin(gait) * 24 * strength
        y += (0.5 - 0.5 * math.cos(2 * gait)) * 5 * strength
        x += math.sin(gait) * 2 * strength
    elif layer.motion_preset == "run":
        gait = 2 * math.pi * 3.2 * motion_time + phase
        rotation += math.sin(gait) * 34 * strength
        y += (0.5 - 0.5 * math.cos(2 * gait)) * 10 * strength
        x += math.sin(gait) * 3 * strength
        scale *= 1 + (0.5 - 0.5 * math.cos(2 * gait)) * 0.035 * strength
    elif layer.motion_preset == "idle":
        y += math.sin(2 * math.pi * 0.8 * motion_time + phase) * 3 * strength
        rotation += math.sin(2 * math.pi * 0.8 * motion_time + phase) * 2 * strength
    return x, y, rotation, scale


def _pose_offsets(preset, role):
    poses = {
        "standing": {"torso": (0, 0, 0), "head": (0, 0, 0), "left_arm": (0, 0, 0), "right_arm": (0, 0, 0), "left_leg": (0, 0, 0), "right_leg": (0, 0, 0)},
        "sitting": {"torso": (0, 18, -5), "head": (0, 12, -4), "left_arm": (-4, 8, -18), "right_arm": (4, 8, 18), "left_leg": (-12, 42, 68), "right_leg": (12, 42, -68)},
        "bending": {"torso": (0, 18, 28), "head": (8, 22, 18), "left_arm": (-8, 18, 18), "right_arm": (8, 18, 18), "left_leg": (-3, 4, -8), "right_leg": (3, 4, -8)},
        "kneeling": {"torso": (0, 12, -4), "head": (0, 8, 0), "left_arm": (-4, 8, -12), "right_arm": (4, 8, 12), "left_leg": (-12, 38, 82), "right_leg": (12, 38, -82)},
        "lying": {"torso": (0, 0, 90), "head": (0, -4, 90), "left_arm": (-4, 4, 82), "right_arm": (4, 4, 98), "left_leg": (-8, 10, 90), "right_leg": (8, 10, 90)},
    }
    return poses.get(preset, {}).get(role, (0, 0, 0))


def _apply_pose_preset(layer, values, time_value=None):
    x, y, rotation, scale = values
    if layer.pose_role == "other":
        return values
    if layer.pose_keyframes and time_value is not None:
        frames = layer.pose_keyframes
        if time_value < frames[0].time:
            return values
        if time_value >= frames[-1].time:
            left = right = frames[-1]
            ratio = 0
        else:
            left = right = frames[0]
            ratio = 0
            for first, second in zip(frames, frames[1:]):
                if first.time <= time_value < second.time:
                    left, right = first, second
                    ratio = (time_value - first.time) / (second.time - first.time)
                    if second.easing == "ease_in_out":
                        ratio = ratio * ratio * (3 - 2 * ratio)
                    break
        start = _pose_offsets(left.preset, layer.pose_role)
        end = _pose_offsets(right.preset, layer.pose_role)
        offsets = tuple(a * left.strength + (b * right.strength - a * left.strength) * ratio for a, b in zip(start, end))
        return x + offsets[0], y + offsets[1], rotation + offsets[2], scale
    dx, dy, dr = _pose_offsets(layer.pose_preset, layer.pose_role)
    strength = layer.pose_strength
    return x + dx * strength, y + dy * strength, rotation + dr * strength, scale

def _resolve_layer_transforms(layer_images, time_value):
    """Resolve local layer transforms through the optional parent hierarchy."""
    layers = {layer.name: (layer, image) for layer, image in layer_images}
    resolved = {}

    def resolve(name):
        if name in resolved:
            return resolved[name]
        layer, _ = layers[name]
        local = _apply_pose_preset(layer, _apply_motion_preset(layer, _sample_keyframes(layer.keyframes, time_value), time_value), time_value)
        x, y, rotation, scale = local
        if layer.parent_layer is not None:
            parent_x, parent_y, parent_rotation, parent_scale = resolve(layer.parent_layer)
            angle = math.radians(parent_rotation)
            scaled_x, scaled_y = x * parent_scale, y * parent_scale
            x = parent_x + scaled_x * math.cos(angle) - scaled_y * math.sin(angle)
            y = parent_y + scaled_x * math.sin(angle) + scaled_y * math.cos(angle)
            rotation += parent_rotation
            scale *= parent_scale
        resolved[name] = (x, y, rotation, scale)
        return resolved[name]

    for layer, _ in layer_images:
        resolve(layer.name)
    return resolved

def _apply_interaction_cues(transforms, request, time_value):
    """Apply synchronized horizontal staging offsets to two root character layers."""
    adjusted = dict(transforms)
    for cue in request.interaction_cues:
        if time_value < cue.start_time:
            continue
        progress = min(1.0, (time_value - cue.start_time) / (cue.end_time - cue.start_time))
        if cue.easing == "ease_in_out":
            progress = progress * progress * (3 - 2 * progress)
        direction = 1 if cue.action == "approach" else -1
        shift = direction * cue.distance * progress / 2
        first, second = cue.participants
        x, y, rotation, scale = adjusted[first]
        adjusted[first] = (x + shift, y, rotation, scale)
        x, y, rotation, scale = adjusted[second]
        adjusted[second] = (x - shift, y, rotation, scale)
    return adjusted


def _resolve_facing_overrides(layer_images, transforms, request, time_value):
    """Face active root characters toward their targets, including rig descendants."""
    by_name = {layer.name: layer for layer, _ in layer_images}
    overrides = {}
    for cue in request.facing_cues:
        if not cue.start_time <= time_value < cue.end_time:
            continue
        subject_x = transforms[cue.character][0]
        target_x = transforms[cue.target][0]
        direction = "left" if target_x < subject_x else "right"
        for layer in by_name.values():
            parent = layer
            while parent.parent_layer is not None:
                parent = by_name[parent.parent_layer]
            if parent.name == cue.character:
                overrides[layer.name] = direction
    return overrides



def _apply_head_orientation_cues(transforms, request, time_value):
    """Add a smooth, temporary rotation to explicitly designated head layers only."""
    adjusted = dict(transforms)
    for cue in request.head_orientation_cues:
        if time_value < cue.start_time or time_value >= cue.end_time:
            continue
        progress = (time_value - cue.start_time) / (cue.end_time - cue.start_time)
        if cue.easing == "ease_in_out":
            progress = progress * progress * (3 - 2 * progress)
        x, y, rotation, scale = adjusted[cue.layer]
        adjusted[cue.layer] = (x, y, rotation + cue.angle_degrees * progress, scale)
    return adjusted



def _apply_eye_gaze_cues(transforms, request, time_value):
    """Apply eased screen-space offsets to explicitly designated eye artwork layers."""
    adjusted = dict(transforms)
    for cue in request.eye_gaze_cues:
        if time_value < cue.start_time or time_value >= cue.end_time:
            continue
        progress = (time_value - cue.start_time) / (cue.end_time - cue.start_time)
        if cue.easing == "ease_in_out":
            progress = progress * progress * (3 - 2 * progress)
        x, y, rotation, scale = adjusted[cue.layer]
        adjusted[cue.layer] = (x + cue.x * progress, y + cue.y * progress, rotation, scale)
    return adjusted



def _apply_eye_target_cues(transforms, request, time_value):
    """Track target positions with bounded offsets on named eye-art layers."""
    adjusted = dict(transforms)
    for cue in request.eye_target_cues:
        if not cue.start_time <= time_value < cue.end_time:
            continue
        progress = (time_value - cue.start_time) / (cue.end_time - cue.start_time)
        if cue.easing == "ease_in_out":
            progress = progress * progress * (3 - 2 * progress)
        eye_x, eye_y, rotation, scale = adjusted[cue.layer]
        target_x, target_y = adjusted[cue.target][:2]
        horizontal = max(-1.0, min(1.0, (target_x - eye_x) / cue.reference_distance))
        vertical = max(-1.0, min(1.0, (target_y - eye_y) / cue.reference_distance))
        adjusted[cue.layer] = (
            eye_x + horizontal * cue.max_x * progress,
            eye_y + vertical * cue.max_y * progress,
            rotation,
            scale,
        )
    return adjusted


def _blink_vertical_scale(cues, layer_name, time_value):
    """Return the vertical eye-art scale for active blink cues, otherwise 1."""
    scale = 1.0
    for cue in cues:
        if cue.layer != layer_name or not cue.start_time <= time_value < cue.end_time:
            continue
        progress = (time_value - cue.start_time) / (cue.end_time - cue.start_time)
        rise_fraction = (1.0 - cue.hold_closed_fraction) / 2.0
        if progress < rise_fraction:
            phase = progress / rise_fraction
            if cue.easing == "ease_in_out":
                phase = phase * phase * (3 - 2 * phase)
            closure = phase
        elif progress <= 1.0 - rise_fraction:
            closure = 1.0
        else:
            phase = (1.0 - progress) / rise_fraction
            if cue.easing == "ease_in_out":
                phase = phase * phase * (3 - 2 * phase)
            closure = phase
        closure = min(1.0, max(0.0, closure))
        scale = min(scale, 1.0 - closure * (1.0 - cue.closed_scale))
    return scale


def _acting_envelope(progress, easing):
    """Return a smooth rise-and-fall envelope for one acting beat."""
    progress = min(1.0, max(0.0, progress))
    phase = progress * 2 if progress <= 0.5 else (1.0 - progress) * 2
    if easing == "ease_in_out":
        phase = phase * phase * (3 - 2 * phase)
    return phase


def _apply_facial_acting_cues(transforms, request, time_value):
    """Coordinate head orientation and eye gaze as one eased acting beat."""
    adjusted = dict(transforms)
    for cue in request.facial_acting_cues:
        if not cue.start_time <= time_value < cue.end_time:
            continue
        progress = (time_value - cue.start_time) / (cue.end_time - cue.start_time)
        strength = _acting_envelope(progress, cue.easing)
        if cue.head_layer is not None:
            x, y, rotation, scale = adjusted[cue.head_layer]
            adjusted[cue.head_layer] = (x, y, rotation + cue.head_angle_degrees * strength, scale)
        if cue.eye_layer is not None:
            x, y, rotation, scale = adjusted[cue.eye_layer]
            adjusted[cue.eye_layer] = (x + cue.eye_x * strength, y + cue.eye_y * strength, rotation, scale)
    return adjusted


def _facial_acting_blink_scale(cues, layer_name, time_value):
    """Return the strongest timed blink embedded in synchronized acting beats."""
    scale = 1.0
    for cue in cues:
        if cue.blink_layer != layer_name:
            continue
        duration = cue.end_time - cue.start_time
        center = cue.start_time + duration * cue.blink_at_fraction
        half_width = duration * cue.blink_duration_fraction / 2
        blink_start, blink_end = center - half_width, center + half_width
        if not blink_start <= time_value < blink_end:
            continue
        progress = (time_value - blink_start) / (blink_end - blink_start)
        closure = math.sin(math.pi * progress) ** 2
        scale = min(scale, 1.0 - closure * (1.0 - cue.closed_scale))
    return scale

def _face_cue_opacity(cue, time_value):
    """Return the cue opacity after applying linear fade-in and fade-out envelopes."""
    opacity = cue.opacity
    if cue.fade_in_seconds > 0:
        opacity *= min(1.0, max(0.0, (time_value - cue.start_time) / cue.fade_in_seconds))
    if cue.fade_out_seconds > 0:
        opacity *= min(1.0, max(0.0, (cue.end_time - time_value) / cue.fade_out_seconds))
    return opacity



def _trim_transparent_bounds(image, pivot_x=0.5, pivot_y=0.5):
    """Trim transparent padding and preserve the pivot in cropped-image coordinates.

    Fully transparent images are left unchanged. The returned pivot remains
    normalized to the returned image, so existing attachment math is preserved.
    """
    if image.mode != "RGBA":
        image = image.convert("RGBA")
    alpha_bounds = image.getchannel("A").getbbox()
    if alpha_bounds is None:
        return image, pivot_x, pivot_y

    left, top, right, bottom = alpha_bounds
    if (left, top, right, bottom) == (0, 0, image.width, image.height):
        return image, pivot_x, pivot_y

    cropped = image.crop(alpha_bounds)
    adjusted_pivot_x = (pivot_x * image.width - left) / cropped.width
    adjusted_pivot_y = (pivot_y * image.height - top) / cropped.height
    return cropped, adjusted_pivot_x, adjusted_pivot_y



def _measure_layer_visible_bounds(layer, image, transform, frame_width, frame_height):
    """Measure one layer's visible alpha AABB after its resolved render transform.

    The result is normalized to the output frame. It mirrors the compositor's
    trim, scale, facing, rotation and pivot placement math. Fully transparent
    layers return None. This measures a single layer, not a semantic character
    silhouette or a union of a rig's descendants.
    """
    if frame_width <= 0 or frame_height <= 0:
        raise ValueError("Frame dimensions must be positive.")
    x, y, rotation, scale = transform
    if not all(math.isfinite(value) for value in (x, y, rotation, scale)):
        raise ValueError("Layer transform values must be finite.")
    if scale <= 0:
        raise ValueError("Layer scale must be positive.")

    image, pivot_x, pivot_y = _trim_transparent_bounds(
        image, layer.pivot_x, layer.pivot_y
    )
    if image.getchannel("A").getbbox() is None:
        return None

    new_size = (
        max(1, round(image.width * scale)),
        max(1, round(image.height * scale)),
    )
    transformed = image.resize(new_size, Image.Resampling.LANCZOS)
    if layer.facing == "left":
        transformed = transformed.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        pivot_x = (1 - pivot_x) * new_size[0]
    else:
        pivot_x *= new_size[0]
    pivot_y *= new_size[1]

    if rotation:
        transformed = transformed.rotate(
            rotation, resample=Image.Resampling.BICUBIC, expand=True
        )
        angle = math.radians(rotation)
        dx, dy = pivot_x - new_size[0] / 2, pivot_y - new_size[1] / 2
        rotated_pivot_x = transformed.width / 2 + dx * math.cos(angle) + dy * math.sin(angle)
        rotated_pivot_y = transformed.height / 2 - dx * math.sin(angle) + dy * math.cos(angle)
    else:
        rotated_pivot_x, rotated_pivot_y = pivot_x, pivot_y

    paste_x = round(frame_width / 2 + x - rotated_pivot_x)
    paste_y = round(frame_height / 2 + y - rotated_pivot_y)
    alpha_bounds = transformed.getchannel("A").getbbox()
    if alpha_bounds is None:
        return None
    left, top, right, bottom = alpha_bounds
    frame_left, frame_top = max(0, paste_x + left), max(0, paste_y + top)
    frame_right = min(frame_width, paste_x + right)
    frame_bottom = min(frame_height, paste_y + bottom)
    if frame_left >= frame_right or frame_top >= frame_bottom:
        return None
    return NormalizedRect(
        left=frame_left / frame_width,
        top=frame_top / frame_height,
        right=frame_right / frame_width,
        bottom=frame_bottom / frame_height,
    )


def _measure_character_visible_bounds(layer_images, transforms, frame_width, frame_height):
    """Aggregate visible layer bounds by root rig, returning one AABB per character.

    A layer belongs to the root reached by following parent_layer links. Invisible
    layers are ignored; roots with no visible pixels are omitted. This is a
    conservative axis-aligned union of rendered layer bounds, not a silhouette.
    """
    by_name = {layer.name: layer for layer, _ in layer_images}
    grouped = {}
    for layer, image in layer_images:
        root = layer
        while root.parent_layer is not None:
            root = by_name[root.parent_layer]
        bounds = _measure_layer_visible_bounds(
            layer, image, transforms[layer.name], frame_width, frame_height
        )
        if bounds is None:
            continue
        if root.name not in grouped:
            grouped[root.name] = [bounds.left, bounds.top, bounds.right, bounds.bottom]
        else:
            current = grouped[root.name]
            current[0] = min(current[0], bounds.left)
            current[1] = min(current[1], bounds.top)
            current[2] = max(current[2], bounds.right)
            current[3] = max(current[3], bounds.bottom)

    return {
        name: NormalizedRect(*edges)
        for name, edges in grouped.items()
    }


def _resolve_frame_transforms(layer_images, request, time_value):
    """Resolve all frame-time rig transforms and animation cue offsets once."""
    transforms = _resolve_layer_transforms(layer_images, time_value)
    transforms = _apply_interaction_cues(transforms, request, time_value)
    transforms = _apply_head_orientation_cues(transforms, request, time_value)
    transforms = _apply_eye_gaze_cues(transforms, request, time_value)
    transforms = _apply_eye_target_cues(transforms, request, time_value)
    return _apply_facial_acting_cues(transforms, request, time_value)


def _validate_rendered_character_composition(
    layer_images, request, time_value, safe_area=None, resolved_transforms=None
):
    """Measure visible root-rig bounds at a timestamp and report portrait issues.

    Facing overrides and eye blink deformation are not included in this geometry
    estimate; results are conservative per-layer AABB unions, not silhouettes.
    """
    transforms = resolved_transforms
    if transforms is None:
        transforms = _resolve_frame_transforms(layer_images, request, time_value)
    subjects = _measure_character_visible_bounds(
        layer_images, transforms, request.width, request.height
    )
    return validate_portrait_composition(subjects, safe_area or VerticalSafeArea())


def _compose_character_frame(
    layer_images, request, time_value, face_images=(), resolved_transforms=None
):
    background = (255, 255, 255, 255) if request.background == "white" else (0, 0, 0, 255)
    width, height = request.width, request.height
    canvas = Image.new("RGBA", (width, height), background)
    transforms = resolved_transforms
    if transforms is None:
        transforms = _resolve_frame_transforms(layer_images, request, time_value)
    facing_overrides = _resolve_facing_overrides(layer_images, transforms, request, time_value)
    for layer, image in layer_images:
        x, y, rotation, scale = transforms[layer.name]
        blink_scale = 1.0
        if layer.pose_role == "eyes":
            blink_scale = min(_blink_vertical_scale(request.blink_cues, layer.name, time_value), _facial_acting_blink_scale(request.facial_acting_cues, layer.name, time_value))
        image, pivot_x, pivot_y = _trim_transparent_bounds(image, layer.pivot_x, layer.pivot_y)
        new_size = (max(1, round(image.width * scale)), max(1, round(image.height * scale * blink_scale)))
        transformed = image.resize(new_size, Image.Resampling.LANCZOS)
        facing = facing_overrides.get(layer.name, layer.facing)
        if facing == "left":
            transformed = transformed.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            pivot_x = (1 - pivot_x) * new_size[0]
        else:
            pivot_x = pivot_x * new_size[0]
        pivot_y = pivot_y * new_size[1]
        if rotation:
            transformed = transformed.rotate(rotation, resample=Image.Resampling.BICUBIC, expand=True)
            angle = math.radians(rotation)
            dx = pivot_x - new_size[0] / 2
            dy = pivot_y - new_size[1] / 2
            rotated_pivot_x = transformed.width / 2 + dx * math.cos(angle) + dy * math.sin(angle)
            rotated_pivot_y = transformed.height / 2 - dx * math.sin(angle) + dy * math.cos(angle)
        else:
            rotated_pivot_x, rotated_pivot_y = pivot_x, pivot_y
        px = round(width / 2 + x - rotated_pivot_x)
        py = round(height / 2 + y - rotated_pivot_y)
        canvas.paste(transformed, (px, py), transformed)

    active = [(cue, image) for cue, image in face_images if cue.start_time <= time_value < cue.end_time]
    for cue, image in sorted(active, key=lambda item: item[0].z_index):
        opacity = _face_cue_opacity(cue, time_value)
        if opacity <= 0:
            continue
        overlay = image
        if opacity < 1:
            overlay = image.copy()
            overlay.putalpha(image.getchannel("A").point(lambda alpha: round(alpha * opacity)))
        px = round(width / 2 + cue.x - image.width / 2)
        py = round(height / 2 + cue.y - image.height / 2)
        canvas.paste(overlay, (px, py), overlay)
    return canvas.convert("RGB")


def render_layered_character(request: LayeredCharacterRequest) -> dict:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg was not found. Install FFmpeg and add it to PATH.")

    asset_dir = (get_settings().media_dir / "assets").resolve()
    layer_images = []
    for layer in sorted(request.layers, key=lambda item: item.z_index):
        path = (asset_dir / layer.image_name).resolve()
        if path.parent != asset_dir or not path.is_file():
            raise ValueError(f"Layer image not found inside assets: {layer.image_name}")
        with Image.open(path) as source:
            image = source.convert("RGBA").copy()
        if image.width * image.height > 40_000_000:
            raise ValueError("Layer image exceeds the 40 megapixel safety limit.")
        layer_images.append((layer, image))

    face_images = []
    for cue in sorted(request.face_cues, key=lambda item: item.z_index):
        path = (asset_dir / cue.image_name).resolve()
        if path.parent != asset_dir or not path.is_file():
            raise ValueError(f"Face overlay image not found inside assets: {cue.image_name}")
        with Image.open(path) as source:
            image = source.convert("RGBA").copy()
        if image.width * image.height > 10_000_000:
            raise ValueError("Face overlay image exceeds the 10 megapixel safety limit.")
        face_images.append((cue, image))

    frame_count = round(request.duration_seconds * request.fps)
    output_dir = get_settings().media_dir / "renders"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_name = f"character-{uuid.uuid4().hex[:12]}.mp4"
    output_path = output_dir / output_name
    command = [
        ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24", "-s", f"{request.width}x{request.height}", "-r", str(request.fps),
        "-i", "-", "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(output_path),
    ]
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        assert process.stdin is not None
        composition_warnings = set()
        for index in range(frame_count):
            t = index / request.fps
            resolved_transforms = None
            if request.validate_composition:
                resolved_transforms = _resolve_frame_transforms(layer_images, request, t)
                composition_warnings.update(
                    _validate_rendered_character_composition(
                        layer_images, request, t,
                        resolved_transforms=resolved_transforms,
                    )
                )
            frame = _compose_character_frame(
                layer_images, request, t, face_images,
                resolved_transforms=resolved_transforms,
            )
            process.stdin.write(frame.tobytes())
        process.stdin.close()
        stderr = process.stderr.read() if process.stderr else b""
        code = process.wait()
        if code:
            raise RuntimeError(f"FFmpeg character render failed: {stderr.decode(errors='replace')[-1200:]}")
    except Exception:
        if process.poll() is None:
            process.kill()
            process.wait()
        if output_path.exists():
            output_path.unlink()
        raise
    return {
        "video_url": f"/media/renders/{output_name}",
        "duration_seconds": request.duration_seconds,
        "fps": request.fps,
        "frame_count": frame_count,
        "resolution": f"{request.width}x{request.height}",
        "layer_count": len(layer_images),
        "face_overlay_count": len(face_images),
        "audio_included": False,
        "motion_presets": sorted({layer.motion_preset for layer, _ in layer_images if layer.motion_preset != "none"}),
        "facial_tracks": sorted({cue.kind for cue, _ in face_images}),
        "composition_validation_enabled": request.validate_composition,
        "composition_warnings": sorted(composition_warnings),
        "note": "Layered 2D animation with timed transparent expression and mouth overlays. Overlay artwork must be supplied as PNG assets; audio-driven lip-sync and automatic facial rigging are not included. Transparent backgrounds are composited onto black for MP4 output.",
    }

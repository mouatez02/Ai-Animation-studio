"""Validated layered-character animation and timed facial overlay models."""
from typing import Literal
from pydantic import BaseModel, Field, model_validator


class LayerKeyframe(BaseModel):
    time: float = Field(ge=0, le=30)
    x: float = Field(default=0, ge=-640, le=640)
    y: float = Field(default=0, ge=-360, le=360)
    rotation: float = Field(default=0, ge=-180, le=180)
    scale: float = Field(default=1, ge=0.1, le=3)
    easing: Literal["linear", "ease_in_out"] = "linear"


class PoseKeyframe(BaseModel):
    time: float = Field(ge=0, le=30)
    preset: Literal["none", "standing", "sitting", "bending", "kneeling", "lying"]
    strength: float = Field(default=1, ge=0, le=1)
    easing: Literal["linear", "ease_in_out"] = "ease_in_out"


class CharacterLayer(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    image_name: str = Field(min_length=1, max_length=180)
    z_index: int = Field(default=0, ge=-100, le=100)
    parent_layer: str | None = Field(default=None, min_length=1, max_length=80)
    pivot_x: float = Field(default=0.5, ge=0, le=1, description="Horizontal pivot as a fraction of image width.")
    pivot_y: float = Field(default=0.5, ge=0, le=1, description="Vertical pivot as a fraction of image height.")
    facing: Literal["left", "right"] = "right"
    motion_preset: Literal["none", "wave", "walk", "run", "idle"] = "none"
    pose_preset: Literal["none", "standing", "sitting", "bending", "kneeling", "lying"] = "none"
    pose_role: Literal["other", "torso", "head", "eyes", "left_arm", "right_arm", "left_leg", "right_leg"] = "other"
    pose_strength: float = Field(default=1, ge=0, le=1)
    pose_keyframes: list[PoseKeyframe] = Field(default_factory=list, max_length=100)
    motion_strength: float = Field(default=1, ge=0, le=2)
    motion_speed: float = Field(default=1, ge=0.1, le=4, description="Speed multiplier for procedural motion.")
    motion_phase: float = Field(default=0, ge=-6.2832, le=6.2832, description="Per-layer phase offset in radians, useful for alternating limbs.")
    keyframes: list[LayerKeyframe] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def validate_keyframes(self):
        times = [frame.time for frame in self.keyframes]
        if times != sorted(times) or len(times) != len(set(times)):
            raise ValueError("Layer keyframe times must be unique and ascending.")
        pose_times = [frame.time for frame in self.pose_keyframes]
        if pose_times != sorted(pose_times) or len(pose_times) != len(set(pose_times)):
            raise ValueError("Pose keyframe times must be unique and ascending.")
        return self


class FaceOverlayCue(BaseModel):
    """A transparent expression or mouth artwork displayed during a time interval."""
    kind: Literal["expression", "mouth"]
    image_name: str = Field(min_length=1, max_length=180)
    start_time: float = Field(ge=0, le=30)
    end_time: float = Field(gt=0, le=30)
    x: float = Field(default=0, ge=-640, le=640, description="Overlay center relative to frame center.")
    y: float = Field(default=0, ge=-360, le=360, description="Overlay center relative to frame center.")
    z_index: int = Field(default=50, ge=-100, le=100)
    opacity: float = Field(default=1, ge=0, le=1)
    fade_in_seconds: float = Field(default=0, ge=0, le=10)
    fade_out_seconds: float = Field(default=0, ge=0, le=10)

    @model_validator(mode="after")
    def validate_interval(self):
        if self.end_time <= self.start_time:
            raise ValueError("Face overlay end_time must be greater than start_time.")
        if self.fade_in_seconds + self.fade_out_seconds > self.end_time - self.start_time:
            raise ValueError("Face overlay fade durations cannot exceed the cue interval.")
        if "/" in self.image_name or "\\" in self.image_name or self.image_name in {".", ".."}:
            raise ValueError("image_name must be a filename inside the assets directory.")
        return self


class CharacterInteractionCue(BaseModel):
    """A synchronized horizontal staging cue for two root character layers."""
    participants: tuple[str, str]
    action: Literal["approach", "separate"]
    start_time: float = Field(ge=0, le=30)
    end_time: float = Field(gt=0, le=30)
    distance: float = Field(default=80, ge=0, le=300)
    easing: Literal["linear", "ease_in_out"] = "ease_in_out"

    @model_validator(mode="after")
    def validate_interaction(self):
        if self.participants[0] == self.participants[1]:
            raise ValueError("Interaction participants must be distinct.")
        if self.end_time <= self.start_time:
            raise ValueError("Interaction end_time must be greater than start_time.")
        return self


class CharacterFacingCue(BaseModel):
    """Temporarily orient one root character toward another root character."""
    character: str = Field(min_length=1, max_length=80)
    target: str = Field(min_length=1, max_length=80)
    start_time: float = Field(ge=0, le=30)
    end_time: float = Field(gt=0, le=30)

    @model_validator(mode="after")
    def validate_facing_cue(self):
        if self.character == self.target:
            raise ValueError("A character cannot face itself.")
        if self.end_time <= self.start_time:
            raise ValueError("Facing cue end_time must be greater than start_time.")
        return self


class HeadOrientationCue(BaseModel):
    """Rotate one explicitly designated head rig layer during a timed cue."""
    layer: str = Field(min_length=1, max_length=80)
    start_time: float = Field(ge=0, le=30)
    end_time: float = Field(gt=0, le=30)
    angle_degrees: float = Field(ge=-75, le=75)
    easing: Literal["linear", "ease_in_out"] = "ease_in_out"

    @model_validator(mode="after")
    def validate_head_interval(self):
        if self.end_time <= self.start_time:
            raise ValueError("Head orientation end_time must be greater than start_time.")
        return self


class EyeGazeCue(BaseModel):
    """Move an explicitly designated eye artwork layer during a timed gaze cue."""
    layer: str = Field(min_length=1, max_length=80)
    start_time: float = Field(ge=0, le=30)
    end_time: float = Field(gt=0, le=30)
    x: float = Field(default=0, ge=-30, le=30, description="Horizontal eye-art offset in pixels.")
    y: float = Field(default=0, ge=-20, le=20, description="Vertical eye-art offset in pixels.")
    easing: Literal["linear", "ease_in_out"] = "ease_in_out"

    @model_validator(mode="after")
    def validate_gaze_interval(self):
        if self.end_time <= self.start_time:
            raise ValueError("Eye gaze end_time must be greater than start_time.")
        return self


class EyeTargetCue(BaseModel):
    """Track a named layer with bounded, eased offsets on a separated eye-art layer."""
    layer: str = Field(min_length=1, max_length=80)
    target: str = Field(min_length=1, max_length=80)
    start_time: float = Field(ge=0, le=30)
    end_time: float = Field(gt=0, le=30)
    max_x: float = Field(default=30, ge=0, le=30)
    max_y: float = Field(default=20, ge=0, le=20)
    reference_distance: float = Field(default=160, ge=20, le=1000)
    easing: Literal["linear", "ease_in_out"] = "ease_in_out"

    @model_validator(mode="after")
    def validate_target_interval(self):
        if self.layer == self.target:
            raise ValueError("Eye target layer must differ from the eye layer.")
        if self.end_time <= self.start_time:
            raise ValueError("Eye target end_time must be greater than start_time.")
        return self


class BlinkCue(BaseModel):
    """A timed blink applied to one separated eye artwork layer."""
    layer: str = Field(min_length=1, max_length=80)
    start_time: float = Field(ge=0, le=30)
    end_time: float = Field(gt=0, le=30)
    closed_scale: float = Field(default=0.08, ge=0.01, le=0.5)
    hold_closed_fraction: float = Field(default=0, ge=0, le=0.5, description="Fraction of the blink interval spent fully closed.")
    easing: Literal["linear", "ease_in_out"] = "ease_in_out"

    @model_validator(mode="after")
    def validate_blink_interval(self):
        if self.end_time <= self.start_time:
            raise ValueError("Blink cue end_time must be greater than start_time.")
        return self


class FacialActingCue(BaseModel):
    """One synchronized acting beat coordinating head, gaze and an optional blink."""
    character: str = Field(min_length=1, max_length=80, description="Root character layer name.")
    start_time: float = Field(ge=0, le=30)
    end_time: float = Field(gt=0, le=30)
    head_layer: str | None = Field(default=None, min_length=1, max_length=80)
    head_angle_degrees: float = Field(default=0, ge=-45, le=45)
    eye_layer: str | None = Field(default=None, min_length=1, max_length=80)
    eye_x: float = Field(default=0, ge=-30, le=30)
    eye_y: float = Field(default=0, ge=-20, le=20)
    blink_layer: str | None = Field(default=None, min_length=1, max_length=80)
    blink_at_fraction: float = Field(default=0.5, ge=0.05, le=0.95)
    blink_duration_fraction: float = Field(default=0.18, ge=0.05, le=0.5)
    closed_scale: float = Field(default=0.08, ge=0.01, le=0.5)
    easing: Literal["linear", "ease_in_out"] = "ease_in_out"

    @model_validator(mode="after")
    def validate_acting_beat(self):
        if self.end_time <= self.start_time:
            raise ValueError("Facial acting end_time must be greater than start_time.")
        if not any((self.head_layer, self.eye_layer, self.blink_layer)):
            raise ValueError("Facial acting cue must target at least one head, eye or blink layer.")
        if self.head_layer is None and self.head_angle_degrees != 0:
            raise ValueError("head_angle_degrees requires head_layer.")
        if self.eye_layer is None and (self.eye_x != 0 or self.eye_y != 0):
            raise ValueError("Eye offsets require eye_layer.")
        return self

class LayeredCharacterRequest(BaseModel):
    duration_seconds: float = Field(default=5, ge=1, le=30)
    fps: int = Field(default=30, ge=12, le=60)
    width: int = Field(default=1080, ge=640, le=1920)
    height: int = Field(default=1920, ge=360, le=1920)
    background: Literal["transparent", "white"] = "transparent"
    validate_composition: bool = Field(default=False, description="Collect non-blocking portrait safe-area and character-overlap diagnostics during rendering.")
    layers: list[CharacterLayer] = Field(min_length=1, max_length=20)
    face_cues: list[FaceOverlayCue] = Field(default_factory=list, max_length=300)
    interaction_cues: list[CharacterInteractionCue] = Field(default_factory=list, max_length=100)
    facing_cues: list[CharacterFacingCue] = Field(default_factory=list, max_length=100)
    head_orientation_cues: list[HeadOrientationCue] = Field(default_factory=list, max_length=100)
    eye_gaze_cues: list[EyeGazeCue] = Field(default_factory=list, max_length=200)
    eye_target_cues: list[EyeTargetCue] = Field(default_factory=list, max_length=200)
    blink_cues: list[BlinkCue] = Field(default_factory=list, max_length=200)
    facial_acting_cues: list[FacialActingCue] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def validate_timeline(self):
        if self.width % 2 or self.height % 2:
            raise ValueError("Character render dimensions must be even numbers.")
        names = [layer.name for layer in self.layers]
        if len(names) != len(set(names)):
            raise ValueError("Character layer names must be unique.")
        by_name = {layer.name: layer for layer in self.layers}
        for layer in self.layers:
            if layer.parent_layer is not None and layer.parent_layer not in by_name:
                raise ValueError(f"Unknown parent layer: {layer.parent_layer}")
            if layer.parent_layer == layer.name:
                raise ValueError("A character layer cannot be its own parent.")
            visited = {layer.name}
            parent = layer.parent_layer
            while parent is not None:
                if parent in visited:
                    raise ValueError("Character layer hierarchy cannot contain cycles.")
                visited.add(parent)
                parent = by_name[parent].parent_layer
        for layer in self.layers:
            if layer.keyframes[-1].time > self.duration_seconds:
                raise ValueError("Keyframe time cannot exceed duration_seconds.")
            if layer.pose_keyframes and layer.pose_keyframes[-1].time > self.duration_seconds:
                raise ValueError("Pose keyframe time cannot exceed duration_seconds.")
            if "/" in layer.image_name or "\\" in layer.image_name or layer.image_name in {".", ".."}:
                raise ValueError("image_name must be a filename inside the assets directory.")
        for cue in self.facing_cues:
            if cue.end_time > self.duration_seconds:
                raise ValueError("Character facing cue cannot exceed duration_seconds.")
            for name in (cue.character, cue.target):
                if name not in by_name:
                    raise ValueError(f"Unknown facing cue character: {name}")
                if by_name[name].parent_layer is not None:
                    raise ValueError("Facing cue characters must be root character layers.")
        for index, cue in enumerate(self.facing_cues):
            for other in self.facing_cues[index + 1:]:
                if cue.character == other.character and max(cue.start_time, other.start_time) < min(cue.end_time, other.end_time):
                    raise ValueError("Facing cues for the same character cannot overlap.")
        for cue in self.interaction_cues:
            if cue.end_time > self.duration_seconds:
                raise ValueError("Character interaction cue cannot exceed duration_seconds.")
            for name in cue.participants:
                if name not in by_name:
                    raise ValueError(f"Unknown interaction participant: {name}")
                if by_name[name].parent_layer is not None:
                    raise ValueError("Interaction participants must be root character layers.")
        for index, cue in enumerate(self.interaction_cues):
            for other in self.interaction_cues[index + 1:]:
                if set(cue.participants) & set(other.participants) and max(cue.start_time, other.start_time) < min(cue.end_time, other.end_time):
                    raise ValueError("Interaction cues for the same participant cannot overlap.")
        for cue in self.head_orientation_cues:
            if cue.end_time > self.duration_seconds:
                raise ValueError("Head orientation cue cannot exceed duration_seconds.")
            if cue.layer not in by_name:
                raise ValueError(f"Unknown head orientation layer: {cue.layer}")
            if by_name[cue.layer].pose_role != "head":
                raise ValueError("Head orientation cue must target a layer with pose_role='head'.")
        for index, cue in enumerate(self.head_orientation_cues):
            for other in self.head_orientation_cues[index + 1:]:
                if cue.layer == other.layer and max(cue.start_time, other.start_time) < min(cue.end_time, other.end_time):
                    raise ValueError("Head orientation cues for the same layer cannot overlap.")
        for cue in self.eye_gaze_cues:
            if cue.end_time > self.duration_seconds:
                raise ValueError("Eye gaze cue cannot exceed duration_seconds.")
            if cue.layer not in by_name:
                raise ValueError(f"Unknown eye gaze layer: {cue.layer}")
            if by_name[cue.layer].pose_role != "eyes":
                raise ValueError("Eye gaze cue must target a layer with pose_role='eyes'.")
        for index, cue in enumerate(self.eye_gaze_cues):
            for other in self.eye_gaze_cues[index + 1:]:
                if cue.layer == other.layer and max(cue.start_time, other.start_time) < min(cue.end_time, other.end_time):
                    raise ValueError("Eye gaze cues for the same layer cannot overlap.")
        for cue in self.eye_target_cues:
            if cue.end_time > self.duration_seconds:
                raise ValueError("Eye target cue cannot exceed duration_seconds.")
            if cue.layer not in by_name:
                raise ValueError(f"Unknown eye target layer: {cue.layer}")
            if by_name[cue.layer].pose_role != "eyes":
                raise ValueError("Eye target cue must target a layer with pose_role='eyes'.")
            if cue.target not in by_name:
                raise ValueError(f"Unknown eye gaze target: {cue.target}")
        for index, cue in enumerate(self.eye_target_cues):
            for other in self.eye_target_cues[index + 1:]:
                if cue.layer == other.layer and max(cue.start_time, other.start_time) < min(cue.end_time, other.end_time):
                    raise ValueError("Eye target cues for the same layer cannot overlap.")
        for cue in self.eye_target_cues:
            for other in self.eye_gaze_cues:
                if cue.layer == other.layer and max(cue.start_time, other.start_time) < min(cue.end_time, other.end_time):
                    raise ValueError("Eye gaze and eye target cues for the same layer cannot overlap.")
        for cue in self.blink_cues:
            if cue.end_time > self.duration_seconds:
                raise ValueError("Blink cue cannot exceed duration_seconds.")
            if cue.layer not in by_name:
                raise ValueError(f"Unknown blink layer: {cue.layer}")
            if by_name[cue.layer].pose_role != "eyes":
                raise ValueError("Blink cue must target a layer with pose_role='eyes'.")
        for index, cue in enumerate(self.blink_cues):
            for other in self.blink_cues[index + 1:]:
                if cue.layer == other.layer and max(cue.start_time, other.start_time) < min(cue.end_time, other.end_time):
                    raise ValueError("Blink cues for the same layer cannot overlap.")
        for cue in self.face_cues:
            if cue.end_time > self.duration_seconds:
                raise ValueError("Face overlay cue cannot exceed duration_seconds.")
        for cue in self.facial_acting_cues:
            if cue.end_time > self.duration_seconds:
                raise ValueError("Facial acting cue cannot exceed duration_seconds.")
            if cue.character not in by_name or by_name[cue.character].parent_layer is not None:
                raise ValueError("Facial acting character must identify a known root character layer.")
            for layer_name, expected_role in ((cue.head_layer, "head"), (cue.eye_layer, "eyes"), (cue.blink_layer, "eyes")):
                if layer_name is None:
                    continue
                if layer_name not in by_name:
                    raise ValueError(f"Unknown facial acting layer: {layer_name}")
                if by_name[layer_name].pose_role != expected_role:
                    raise ValueError(f"Facial acting layer '{layer_name}' must have pose_role='{expected_role}'.")
                parent = by_name[layer_name]
                while parent.parent_layer is not None:
                    parent = by_name[parent.parent_layer]
                if parent.name != cue.character:
                    raise ValueError("Facial acting target layers must belong to the named root character.")
            for layer_name, existing_cues, label in (
                (cue.head_layer, self.head_orientation_cues, "head orientation"),
                (cue.eye_layer, self.eye_gaze_cues + self.eye_target_cues, "eye movement"),
                (cue.blink_layer, self.blink_cues, "blink"),
            ):
                if layer_name is not None and any(
                    item.layer == layer_name and max(cue.start_time, item.start_time) < min(cue.end_time, item.end_time)
                    for item in existing_cues
                ):
                    raise ValueError(f"Facial acting cue conflicts with an existing {label} cue.")
        for index, cue in enumerate(self.facial_acting_cues):
            for other in self.facial_acting_cues[index + 1:]:
                if cue.character == other.character and max(cue.start_time, other.start_time) < min(cue.end_time, other.end_time):
                    raise ValueError("Facial acting cues for the same character cannot overlap.")

        for kind in ("expression", "mouth"):
            cues = sorted((cue for cue in self.face_cues if cue.kind == kind), key=lambda cue: cue.start_time)
            for previous, current in zip(cues, cues[1:]):
                if current.start_time < previous.end_time:
                    raise ValueError(f"{kind.capitalize()} cues cannot overlap.")
        return self

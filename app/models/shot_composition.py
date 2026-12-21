"""Models for compositing a generated background and transparent character cutouts."""
from typing import Literal
from pydantic import BaseModel, Field, model_validator


class ShotCharacterPlacement(BaseModel):
    image_name: str = Field(min_length=1, max_length=180)
    x: float = Field(default=0, ge=-1920, le=1920, description="Character center relative to frame center.")
    y: float = Field(default=0, ge=-1920, le=1920, description="Character center relative to frame center.")
    scale: float = Field(default=1, ge=0.05, le=4)
    z_index: int = Field(default=0, ge=-100, le=100)
    motion: Literal["none", "idle", "walk", "wave"] = "none"
    facing: Literal["left", "right", "front"] = "front"
    gaze: Literal["camera", "left", "right", "up", "down", "other_character"] = "camera"
    expression: Literal["neutral", "happy", "sad", "angry", "surprised", "afraid", "curious"] = "neutral"
    gesture: str = Field(default="", max_length=240)
    motion_strength: float = Field(default=1, ge=0, le=2)

    @model_validator(mode="after")
    def validate_filename(self):
        if "/" in self.image_name or "\\" in self.image_name or self.image_name in {".", ".."}:
            raise ValueError("Character image must be a filename inside media/assets.")
        return self


class ShotFaceOverlayCue(BaseModel):
    image_name: str = Field(min_length=1, max_length=180)
    start_time: float = Field(ge=0)
    end_time: float = Field(gt=0)
    x: float = Field(default=0, ge=-1280, le=1280, description="Overlay center relative to frame center.")
    y: float = Field(default=0, ge=-720, le=720, description="Overlay center relative to frame center.")
    z_index: int = Field(default=60, ge=-100, le=100)
    scale: float = Field(default=1, ge=0.1, le=4, description="Scale relative to the generated face overlay artwork.")

    @model_validator(mode="after")
    def validate_interval_and_name(self):
        if self.end_time <= self.start_time:
            raise ValueError("Face overlay end_time must be after start_time.")
        if "/" in self.image_name or "\\" in self.image_name or self.image_name in {".", ".."}:
            raise ValueError("Face overlay must be a filename inside media/assets.")
        return self


class CameraMoveCue(BaseModel):
    """Ease the virtual camera toward a zoom and normalized framing offset."""
    start_time: float = Field(ge=0)
    end_time: float = Field(gt=0)
    zoom: float = Field(default=1, ge=1, le=1.5)
    pan_x: float = Field(default=0, ge=-1, le=1, description="Horizontal crop offset normalized to available crop range.")
    pan_y: float = Field(default=0, ge=-1, le=1, description="Vertical crop offset normalized to available crop range.")
    easing: Literal["linear", "ease_in_out"] = "ease_in_out"

    @model_validator(mode="after")
    def validate_interval(self):
        if self.end_time <= self.start_time:
            raise ValueError("Camera cue end_time must be after start_time.")
        return self


class ShotCompositionRequest(BaseModel):
    title: str = Field(default="shot", min_length=1, max_length=120)
    background_image: str = Field(min_length=1, max_length=180)
    characters: list[ShotCharacterPlacement] = Field(default_factory=list, max_length=12)
    face_cues: list[ShotFaceOverlayCue] = Field(default_factory=list, max_length=500)
    duration_seconds: float = Field(default=5, ge=1, le=30)
    fps: int = Field(default=30, ge=12, le=60)
    width: int = Field(default=1080, ge=640, le=1920)
    height: int = Field(default=1920, ge=360, le=1920)
    camera_motion: Literal["none", "slow_zoom", "pan_left", "pan_right"] = "none"
    camera_cues: list[CameraMoveCue] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def validate_assets_and_dimensions(self):
        for name in (self.background_image, *(item.image_name for item in self.characters), *(cue.image_name for cue in self.face_cues)):
            if "/" in name or "\\" in name or name in {".", ".."}:
                raise ValueError("Asset names must be filenames inside media/assets.")
        if any(cue.end_time > self.duration_seconds for cue in self.face_cues):
            raise ValueError("Face overlay cues must fit within the shot duration.")
        if any(cue.end_time > self.duration_seconds for cue in self.camera_cues):
            raise ValueError("Camera cues must fit within the shot duration.")
        ordered_camera_cues = sorted(self.camera_cues, key=lambda cue: cue.start_time)
        for previous, current in zip(ordered_camera_cues, ordered_camera_cues[1:]):
            if current.start_time < previous.end_time:
                raise ValueError("Camera cue intervals cannot overlap.")
        if self.width % 2 or self.height % 2:
            raise ValueError("Video width and height must be even numbers.")
        return self


class ShotCompositionResponse(BaseModel):
    title: str
    video_url: str
    duration_seconds: float
    fps: int
    frame_count: int
    resolution: str
    character_count: int
    camera_motion: str
    audio_included: bool = False

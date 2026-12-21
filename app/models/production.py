from typing import Literal
from pydantic import BaseModel, Field, model_validator


class EpisodeRequest(BaseModel):
    brief: str = Field(min_length=20, max_length=12000)
    target_duration_seconds: int = Field(default=60, ge=15, le=600)
    language: str = Field(default="en", min_length=2, max_length=12)
    visual_style: str = Field(default="stylized 2D cartoon", max_length=160)


class CharacterBible(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=80)
    role: str = Field(default="", max_length=300)
    appearance_prompt: str = Field(min_length=10, max_length=1200)
    voice_profile: str = Field(default="", max_length=500)
    personality: str = Field(default="", max_length=500)


class DialogueLine(BaseModel):
    character_id: str = Field(min_length=1, max_length=40)
    text: str = Field(min_length=1, max_length=1600)
    delivery: str = Field(default="natural", max_length=120)
    start_hint_seconds: float = Field(default=0, ge=0)
    allow_same_speaker_overlap: bool = Field(
        default=False,
        description="Mark this line as an intentional overlap with another line by the same character.",
    )


class CaptionCue(BaseModel):
    text: str = Field(min_length=1, max_length=300)
    start_hint_seconds: float = Field(default=0, ge=0)
    end_hint_seconds: float = Field(default=1, gt=0)


class AudioCue(BaseModel):
    kind: Literal["sfx"]
    description: str = Field(min_length=3, max_length=500)
    start_hint_seconds: float = Field(default=0, ge=0)
    duration_hint_seconds: float = Field(default=2, gt=0, le=22)
    volume: float = Field(default=0.8, ge=0, le=2, description="Relative sound-effect gain in the final episode mix.")
    fade_in_seconds: float = Field(default=0, ge=0, le=10)
    fade_out_seconds: float = Field(default=0, ge=0, le=10)

    @model_validator(mode="after")
    def validate_fades_fit_effect(self):
        if self.fade_in_seconds + self.fade_out_seconds > self.duration_hint_seconds:
            raise ValueError("Sound-effect fade durations cannot exceed its duration.")
        return self




class CharacterActingCue(BaseModel):
    """Shot-specific staging and performance instructions for one character."""
    character_id: str = Field(min_length=1, max_length=40)
    screen_position: Literal["left", "center", "right"] = "center"
    x: float = Field(default=0, ge=-1, le=1, description="Horizontal offset from frame center, normalized.")
    y: float = Field(default=0.15, ge=-1, le=1, description="Vertical offset from frame center, normalized.")
    scale: float = Field(default=0.85, ge=0.2, le=2.5)
    facing: Literal["left", "right", "front"] = "front"
    gaze: Literal["camera", "left", "right", "up", "down", "other_character"] = "camera"
    expression: Literal["neutral", "happy", "sad", "angry", "surprised", "afraid", "curious"] = "neutral"
    body_pose: Literal["standing", "walking", "running", "sitting", "waving", "reacting", "idle"] = "standing"
    gesture: str = Field(default="", max_length=240)
    intensity: float = Field(default=0.8, ge=0, le=2)


class ShotPlan(BaseModel):
    id: str
    location: str = Field(default="", max_length=500)
    visual_prompt: str = Field(min_length=10, max_length=1800)
    action: str = Field(default="", max_length=1000)
    camera: str = Field(default="medium shot", max_length=300)
    shot_type: Literal["wide", "medium", "close_up", "extreme_close_up"] = "medium"
    camera_motion: Literal["none", "slow_zoom", "pan_left", "pan_right"] = "none"
    acting_cues: list[CharacterActingCue] = Field(default_factory=list, max_length=12)
    character_ids: list[str] = Field(default_factory=list, max_length=12)
    narration: str = Field(default="", max_length=1600)
    narration_start_hint_seconds: float = Field(default=0, ge=0)
    dialogue: list[DialogueLine] = Field(default_factory=list, max_length=30)
    captions: list[CaptionCue] = Field(default_factory=list, max_length=40)
    audio_cues: list[AudioCue] = Field(default_factory=list, max_length=30)
    duration_hint_seconds: float = Field(default=5, gt=0, le=60)


class EpisodePlan(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    logline: str = Field(default="", max_length=500)
    target_duration_seconds: int = Field(ge=15, le=600)
    visual_style: str = Field(max_length=200)
    characters: list[CharacterBible] = Field(min_length=1, max_length=20)
    shots: list[ShotPlan] = Field(min_length=1, max_length=100)
    production_notes: list[str] = Field(default_factory=list, max_length=30)


def normalized_shot_durations(plan: EpisodePlan) -> list[float]:
    """Scale shot hints onto the exact episode timeline used by the renderer."""
    raw = [shot.duration_hint_seconds for shot in plan.shots]
    total = sum(raw) or float(len(raw))
    return [plan.target_duration_seconds * value / total for value in raw]

"""Models for assembling rendered shots into a complete episode."""
from pydantic import BaseModel, Field, field_validator, model_validator
from app.models.production import CaptionCue


class ShotRenderInput(BaseModel):
    shot_id: str = Field(min_length=1, max_length=80)
    video_url: str = Field(pattern=r"^/media/renders/[A-Za-z0-9_.-]+\.mp4$")
    duration_seconds: float = Field(gt=0, le=120)
    captions: list[CaptionCue] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def captions_fit_shot(self):
        for cue in self.captions:
            if cue.start_hint_seconds >= self.duration_seconds or cue.end_hint_seconds > self.duration_seconds:
                raise ValueError("Caption timing must fit inside its rendered shot.")
        return self


class EpisodeRenderRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    shots: list[ShotRenderInput] = Field(min_length=1, max_length=100)
    fps: int = Field(default=24, ge=12, le=60)
    width: int = Field(default=1280, ge=320, le=1920)
    height: int = Field(default=720, ge=320, le=1920)
    audio_url: str | None = Field(default=None, pattern=r"^/media/audio/[A-Za-z0-9_.-]+\.mp3$")

    @field_validator("width", "height")
    @classmethod
    def dimensions_must_be_even(cls, value: int):
        if value % 2:
            raise ValueError("Video dimensions must be even numbers.")
        return value

    @model_validator(mode="after")
    def shot_ids_must_be_unique(self):
        ids = [shot.shot_id for shot in self.shots]
        if len(ids) != len(set(ids)):
            raise ValueError("shot_id values must be unique.")
        return self


class EpisodeRenderResponse(BaseModel):
    title: str
    video_url: str
    subtitle_url: str
    duration_seconds: float
    shot_count: int
    fps: int
    resolution: str
    audio_included: bool

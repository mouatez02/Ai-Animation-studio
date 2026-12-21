"""Models for assembling rendered shots into a complete episode."""
from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.production import CaptionCue


class ShotRenderInput(BaseModel):
    shot_id: str = Field(min_length=1, max_length=80)
    video_url: str = Field(pattern=r"^/media/renders/[A-Za-z0-9_.-]+\.mp4$")
    duration_seconds: float = Field(gt=0, le=120)
    transition_after_seconds: float = Field(default=0, ge=0, le=3, description="Crossfade overlap with the following shot; zero keeps a hard cut.")
    captions: list[CaptionCue] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def captions_fit_shot(self):
        for cue in self.captions:
            if cue.start_hint_seconds >= self.duration_seconds or cue.end_hint_seconds > self.duration_seconds:
                raise ValueError("Caption timing must fit inside its rendered shot.")
        if self.transition_after_seconds >= self.duration_seconds:
            raise ValueError("Shot transition must be shorter than its shot duration.")
        return self


class EpisodeRenderRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    shots: list[ShotRenderInput] = Field(min_length=1, max_length=100)
    fps: int = Field(default=30, ge=12, le=60)
    width: int = Field(default=1080, ge=320, le=1920)
    height: int = Field(default=1920, ge=320, le=1920)
    audio_url: str | None = Field(default=None, pattern=r"^/media/audio/[A-Za-z0-9_.-]+\.mp3$")
    burn_captions: bool = Field(default=False, description="Burn timed captions into the MP4 inside the portrait safe area.")

    @field_validator("width", "height")
    @classmethod
    def dimensions_must_be_even(cls, value: int):
        if value % 2:
            raise ValueError("Video dimensions must be even numbers.")
        return value

    @model_validator(mode="after")
    def validate_shot_sequence(self):
        if self.burn_captions and not any(shot.captions for shot in self.shots):
            raise ValueError("Burned-in captions require at least one caption cue.")
        ids = [shot.shot_id for shot in self.shots]
        if len(ids) != len(set(ids)):
            raise ValueError("shot_id values must be unique.")
        if self.shots[-1].transition_after_seconds:
            raise ValueError("The final shot cannot transition to a following shot.")
        for current, following in zip(self.shots, self.shots[1:]):
            if current.transition_after_seconds >= following.duration_seconds:
                raise ValueError("A shot transition must be shorter than the following shot duration.")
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
    captions_burned_in: bool = False

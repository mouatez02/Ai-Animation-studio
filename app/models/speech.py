"""Request and response models for speech generation."""
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.models.production import EpisodePlan


class SpeechRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    voice_id: str = Field(min_length=1, max_length=120)
    model_id: str = Field(default="eleven_multilingual_v2", min_length=1, max_length=120)
    output_format: str = Field(default="mp3_44100_128", pattern=r"^mp3_\d+_\d+$")


class SpeechResponse(BaseModel):
    provider: str
    voice_id: str
    model_id: str
    audio_url: str
    format: str


class EpisodeSpeechRequest(BaseModel):
    plan: EpisodePlan
    voice_assignments: dict[str, str] = Field(default_factory=dict, description="Map each speaking character ID to an ElevenLabs voice ID.")
    narrator_voice_id: str | None = Field(default=None, min_length=1, max_length=120, description="Stable ElevenLabs voice ID used for all narrator lines.")
    model_id: str = Field(default="eleven_multilingual_v2", min_length=1, max_length=120)
    output_format: str = Field(default="mp3_44100_128", pattern=r"^mp3_\d+_\d+$")


class EpisodeSpeechResponse(BaseModel):
    provider: str
    title: str
    line_count: int
    audio_tracks: list[dict]


class AudioMixTrack(BaseModel):
    audio_url: str = Field(pattern=r"^/media/audio/[A-Za-z0-9_.-]+\.mp3$")
    start_seconds: float = Field(default=0, ge=0, le=3600, allow_inf_nan=False)
    end_seconds: float | None = Field(default=None, gt=0, le=3600, allow_inf_nan=False, description="Optional absolute end time on the episode timeline.")
    volume: float = Field(default=1, ge=0, le=2, allow_inf_nan=False)
    fade_in_seconds: float = Field(default=0, ge=0, le=30, allow_inf_nan=False)
    fade_out_seconds: float = Field(default=0, ge=0, le=30, allow_inf_nan=False)
    track_type: Literal["narration", "dialogue", "music", "sfx"] = "dialogue"

    @model_validator(mode="after")
    def validate_track_timing(self):
        if self.end_seconds is not None:
            if self.end_seconds <= self.start_seconds:
                raise ValueError("Track end_seconds must be greater than start_seconds.")
            if self.fade_in_seconds + self.fade_out_seconds > self.end_seconds - self.start_seconds:
                raise ValueError("Track fade durations cannot exceed its timeline interval.")
        return self


class AudioMixRequest(BaseModel):
    title: str = Field(default="episode", min_length=1, max_length=120)
    duration_seconds: float = Field(ge=1, le=600, allow_inf_nan=False)
    tracks: list[AudioMixTrack] = Field(min_length=1, max_length=200)
    normalize: bool = True
    duck_music_under_speech: bool = Field(default=False, description="Automatically lower music while narration or dialogue is present.")

    @model_validator(mode="after")
    def validate_tracks_fit_episode(self):
        for track in self.tracks:
            if track.start_seconds >= self.duration_seconds:
                raise ValueError("Every audio track must start before the episode ends.")
            end = track.end_seconds if track.end_seconds is not None else self.duration_seconds
            if end > self.duration_seconds:
                raise ValueError("Audio track end_seconds cannot exceed episode duration.")
            if track.fade_in_seconds + track.fade_out_seconds > end - track.start_seconds:
                raise ValueError("Track fade durations cannot exceed its effective timeline interval.")
        return self


class AudioMixResponse(BaseModel):
    audio_url: str
    duration_seconds: float
    measured_duration_seconds: float | None = Field(
        default=None,
        gt=0,
        allow_inf_nan=False,
        description="Optional FFprobe measurement of the encoded file; does not alter the requested mix duration.",
    )
    track_count: int
    format: str = "mp3"


class VideoAudioMuxRequest(BaseModel):
    video_url: str = Field(pattern=r"^/media/renders/[A-Za-z0-9_.-]+\.mp4$")
    audio_url: str = Field(pattern=r"^/media/audio/[A-Za-z0-9_.-]+\.mp3$")
    title: str = Field(default="episode-final", min_length=1, max_length=120)


class VideoAudioMuxResponse(BaseModel):
    video_url: str
    format: str = "mp4"
    audio_included: bool = True

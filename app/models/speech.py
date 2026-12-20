"""Request and response models for speech generation."""
from pydantic import BaseModel, Field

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
    start_seconds: float = Field(default=0, ge=0, le=3600)
    volume: float = Field(default=1, ge=0, le=2)
    track_type: str = Field(default="dialogue", pattern=r"^(narration|dialogue|music|sfx|ambience)$")


class AudioMixRequest(BaseModel):
    title: str = Field(default="episode", min_length=1, max_length=120)
    duration_seconds: float = Field(ge=1, le=600)
    tracks: list[AudioMixTrack] = Field(min_length=1, max_length=200)
    normalize: bool = True


class AudioMixResponse(BaseModel):
    audio_url: str
    duration_seconds: float
    track_count: int
    format: str = "mp3"


class VideoAudioMuxRequest(BaseModel):
    video_url: str = Field(pattern=r"^/media/renders/[A-Za-z0-9_.-]+\\.mp4$")
    audio_url: str = Field(pattern=r"^/media/audio/[A-Za-z0-9_.-]+\\.mp3$")
    title: str = Field(default="episode-final", min_length=1, max_length=120)


class VideoAudioMuxResponse(BaseModel):
    video_url: str
    format: str = "mp4"
    audio_included: bool = True

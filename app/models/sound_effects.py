"""Episode sound-effect generation models."""
from pydantic import BaseModel, Field

from app.models.production import EpisodePlan


class EpisodeSfxRequest(BaseModel):
    plan: EpisodePlan
    max_effects: int = Field(default=60, ge=1, le=100)
    prompt_influence: float = Field(default=0.5, ge=0, le=1)


class SoundEffectTrack(BaseModel):
    shot_id: str
    shot_index: int
    cue_index: int
    description: str
    start_seconds: float
    duration_seconds: float
    audio_url: str
    provider: str = "ElevenLabs"
    status: str = "generated"


class EpisodeSfxResponse(BaseModel):
    title: str
    effect_count: int
    audio_tracks: list[SoundEffectTrack]



class EpisodeAudioProductionRequest(BaseModel):
    plan: EpisodePlan
    narrator_voice_id: str | None = Field(default=None, min_length=1, max_length=120)
    voice_assignments: dict[str, str] = Field(default_factory=dict)
    max_effects: int = Field(default=60, ge=1, le=100)
    prompt_influence: float = Field(default=0.5, ge=0, le=1)
    normalize: bool = True


class EpisodeAudioProductionResponse(BaseModel):
    title: str
    audio_url: str
    duration_seconds: float
    voice_track_count: int
    sound_effect_count: int
    track_count: int

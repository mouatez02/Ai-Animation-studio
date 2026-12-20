"""Request and response models for speech generation."""
from pydantic import BaseModel, Field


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

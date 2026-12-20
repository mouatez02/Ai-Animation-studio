from typing import Literal
from pydantic import BaseModel, Field


ProviderState = Literal["ready", "not_configured", "missing_dependency"]


class ProviderCapability(BaseModel):
    provider: str
    state: ProviderState
    available: bool
    detail: str


class CapabilityReport(BaseModel):
    planning: ProviderCapability
    image_generation: ProviderCapability
    speech_generation: ProviderCapability
    audio_generation: ProviderCapability
    animation_rendering: ProviderCapability
    final_video: ProviderCapability
    next_setup_steps: list[str] = Field(default_factory=list)

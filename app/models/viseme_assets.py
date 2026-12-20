"""Procedural mouth-art asset generation models."""
from typing import Literal
from pydantic import BaseModel, Field, model_validator


class VisemeAssetRequest(BaseModel):
    character_id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")
    style: Literal["simple_cartoon", "outlined_cartoon"] = "outlined_cartoon"
    width: int = Field(default=256, ge=96, le=1024)
    height: int = Field(default=128, ge=64, le=512)
    mouth_color: str = Field(default="#35191B", pattern=r"^#[0-9A-Fa-f]{6}$")
    outline_color: str = Field(default="#241719", pattern=r"^#[0-9A-Fa-f]{6}$")
    teeth_color: str = Field(default="#FFF8E8", pattern=r"^#[0-9A-Fa-f]{6}$")
    tongue_color: str = Field(default="#D96878", pattern=r"^#[0-9A-Fa-f]{6}$")
    outline_width: int = Field(default=7, ge=1, le=20)


class VisemeAssetItem(BaseModel):
    viseme: str
    image_name: str
    file_url: str
    width: int
    height: int


class VisemeAssetResponse(BaseModel):
    character_id: str
    style: str
    assets: list[VisemeAssetItem]
    count: int
    note: str


class CharacterLipSyncRequest(VisemeAssetRequest):
    text: str = Field(min_length=1, max_length=5000)
    voice_id: str = Field(min_length=1, max_length=120)
    model_id: str = Field(default="eleven_multilingual_v2", min_length=1, max_length=120)
    output_format: str = Field(default="mp3_44100_128", pattern=r"^mp3_\\d+_\\d+$")
    x: float = Field(default=0, ge=-640, le=640)
    y: float = Field(default=0, ge=-360, le=360)
    z_index: int = Field(default=60, ge=-100, le=100)
    start_offset_seconds: float = Field(default=0, ge=0, le=600)


class CharacterLipSyncResponse(BaseModel):
    character_id: str
    audio_url: str
    duration_seconds: float
    cue_count: int
    cues: list[dict]
    viseme_assets: list[VisemeAssetItem]
    method: str
    note: str

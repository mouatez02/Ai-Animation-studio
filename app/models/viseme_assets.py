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

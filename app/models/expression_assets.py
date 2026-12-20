"""Request and response models for procedural cartoon expression overlays."""
from typing import Literal

from pydantic import BaseModel, Field


ExpressionName = Literal["neutral", "happy", "sad", "angry", "surprised", "afraid", "curious"]


class ExpressionAssetRequest(BaseModel):
    character_id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")
    expression: ExpressionName
    width: int = Field(default=256, ge=96, le=1024)
    height: int = Field(default=128, ge=64, le=512)
    eye_color: str = Field(default="#FFF8E8", pattern=r"^#[0-9A-Fa-f]{6}$")
    pupil_color: str = Field(default="#241719", pattern=r"^#[0-9A-Fa-f]{6}$")
    outline_color: str = Field(default="#241719", pattern=r"^#[0-9A-Fa-f]{6}$")
    brow_color: str = Field(default="#4A2D25", pattern=r"^#[0-9A-Fa-f]{6}$")
    outline_width: int = Field(default=6, ge=1, le=20)


class ExpressionAssetResponse(BaseModel):
    character_id: str
    expression: ExpressionName
    image_name: str
    file_url: str
    width: int
    height: int
    transparent: bool

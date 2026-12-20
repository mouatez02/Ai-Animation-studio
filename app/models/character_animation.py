"""Validated layered-character animation request models."""
from typing import Literal
from pydantic import BaseModel, Field, model_validator


class LayerKeyframe(BaseModel):
    time: float = Field(ge=0, le=30)
    x: float = Field(default=0, ge=-640, le=640)
    y: float = Field(default=0, ge=-360, le=360)
    rotation: float = Field(default=0, ge=-180, le=180)
    scale: float = Field(default=1, ge=0.1, le=3)


class CharacterLayer(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    image_name: str = Field(min_length=1, max_length=180)
    z_index: int = Field(default=0, ge=-100, le=100)
    pivot_x: float = Field(default=0.5, ge=0, le=1, description="Horizontal pivot as a fraction of image width.")
    pivot_y: float = Field(default=0.5, ge=0, le=1, description="Vertical pivot as a fraction of image height.")
    motion_preset: Literal["none", "wave", "walk", "idle"] = "none"
    motion_strength: float = Field(default=1, ge=0, le=2)
    keyframes: list[LayerKeyframe] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def validate_keyframes(self):
        times = [frame.time for frame in self.keyframes]
        if times != sorted(times) or len(times) != len(set(times)):
            raise ValueError("Layer keyframe times must be unique and ascending.")
        return self


class LayeredCharacterRequest(BaseModel):
    duration_seconds: float = Field(default=5, ge=1, le=30)
    fps: int = Field(default=24, ge=12, le=30)
    background: Literal["transparent", "white"] = "transparent"
    layers: list[CharacterLayer] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def validate_timeline(self):
        for layer in self.layers:
            if layer.keyframes[-1].time > self.duration_seconds:
                raise ValueError("Keyframe time cannot exceed duration_seconds.")
            if "/" in layer.image_name or "\\" in layer.image_name or layer.image_name in {".", ".."}:
                raise ValueError("image_name must be a filename inside the assets directory.")
        return self

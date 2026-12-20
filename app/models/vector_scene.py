"""Declarative vector scene models for code-driven 2D animation."""
from typing import Literal
from pydantic import BaseModel, Field, model_validator


class VectorObject(BaseModel):
    id: str = Field(min_length=1, max_length=80)
    kind: Literal["ellipse", "rectangle", "rounded_rectangle", "polygon", "line"]
    x: float = Field(ge=-2000, le=3000)
    y: float = Field(ge=-2000, le=2000)
    width: float = Field(default=100, gt=0, le=3000)
    height: float = Field(default=100, gt=0, le=2000)
    fill: str = Field(default="#FFFFFF", pattern=r"^#[0-9A-Fa-f]{6}$")
    stroke: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    stroke_width: float = Field(default=0, ge=0, le=40)
    rotation: float = Field(default=0, ge=-360, le=360)
    radius: float = Field(default=18, ge=0, le=500)
    points: list[tuple[float, float]] = Field(default_factory=list, max_length=100)
    motion: Literal["none", "float", "walk_bob", "sway", "pulse"] = "none"
    motion_strength: float = Field(default=1, ge=0, le=2)

    @model_validator(mode="after")
    def validate_shape(self):
        if self.kind == "polygon" and len(self.points) < 3:
            raise ValueError("Polygon objects require at least three points.")
        if self.kind == "line" and len(self.points) != 2:
            raise ValueError("Line objects require exactly two points.")
        return self


class VectorSceneRequest(BaseModel):
    title: str = Field(default="Animated scene", min_length=1, max_length=120)
    duration_seconds: float = Field(default=5, ge=1, le=30)
    fps: int = Field(default=24, ge=12, le=30)
    width: int = Field(default=1280, ge=320, le=1920)
    height: int = Field(default=720, ge=320, le=1920)
    background: str = Field(default="#87BCE8", pattern=r"^#[0-9A-Fa-f]{6}$")
    objects: list[VectorObject] = Field(min_length=1, max_length=250)

    @model_validator(mode="after")
    def validate_scene(self):
        if self.width % 2 or self.height % 2:
            raise ValueError("Scene dimensions must be even.")
        ids = [item.id for item in self.objects]
        if len(ids) != len(set(ids)):
            raise ValueError("Vector object IDs must be unique.")
        return self


class VectorSceneResponse(BaseModel):
    title: str
    video_url: str
    duration_seconds: float
    fps: int
    frame_count: int
    resolution: str
    object_count: int
    audio_included: bool = False

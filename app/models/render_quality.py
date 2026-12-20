"""Models for final episode quality checks."""
from pydantic import BaseModel, Field


class RenderQualityRequest(BaseModel):
    video_url: str = Field(pattern=r"^/media/renders/[A-Za-z0-9_.-]+\\.mp4$")
    subtitle_url: str | None = Field(default=None, pattern=r"^/media/captions/[A-Za-z0-9_.-]+\\.srt$")
    expected_duration_seconds: float | None = Field(default=None, gt=0, le=7200)
    expected_width: int | None = Field(default=None, ge=320, le=3840)
    expected_height: int | None = Field(default=None, ge=320, le=2160)
    duration_tolerance_seconds: float = Field(default=1.0, ge=0.1, le=10)


class RenderQualityCheck(BaseModel):
    name: str
    passed: bool
    details: str


class RenderQualityResponse(BaseModel):
    video_url: str
    passed: bool
    duration_seconds: float
    width: int
    height: int
    fps: float
    has_video: bool
    has_audio: bool
    subtitle_present: bool
    checks: list[RenderQualityCheck]

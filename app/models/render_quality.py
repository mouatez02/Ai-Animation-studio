"""Models for final episode quality checks."""
from pydantic import BaseModel, Field


class RenderQualityRequest(BaseModel):
    video_url: str = Field(pattern=r"^/media/renders/[A-Za-z0-9_.-]+\.mp4$")
    subtitle_url: str | None = Field(default=None, pattern=r"^/media/captions/[A-Za-z0-9_.-]+\.srt$")
    expected_duration_seconds: float | None = Field(default=None, gt=0, le=7200)
    expected_width: int | None = Field(default=None, ge=320, le=3840)
    expected_height: int | None = Field(default=None, ge=320, le=2160)
    expected_fps: float | None = Field(default=None, gt=0, le=120)
    fps_tolerance: float = Field(default=0.1, ge=0, le=5)
    duration_tolerance_seconds: float = Field(default=1.0, ge=0.1, le=10)
    sample_fps: float = Field(default=1.0, ge=0.2, le=2.0)
    black_luma_threshold: int = Field(default=8, ge=0, le=32)
    max_black_frame_ratio: float = Field(default=0.15, ge=0, le=1)


class RenderQualityCheck(BaseModel):
    name: str
    passed: bool
    details: str


class RenderQualityResponse(BaseModel):
    video_url: str
    passed: bool
    duration_seconds: float
    video_duration_seconds: float | None = None
    audio_duration_seconds: float | None = None
    audio_video_duration_delta_seconds: float | None = None
    width: int
    height: int
    fps: float
    has_video: bool
    has_audio: bool
    subtitle_present: bool
    subtitle_cue_count: int = 0
    subtitle_malformed_cues: int = 0
    subtitle_out_of_bounds_cues: int = 0
    subtitle_overlapping_cues: int = 0
    subtitle_out_of_order_cues: int = 0
    sampled_frames: int
    black_frames: int
    black_frame_ratio: float
    decode_valid: bool
    audio_peak_dbfs: float | None = None
    audio_mean_dbfs: float | None = None
    silence_segments: list[dict] = Field(default_factory=list)
    checks: list[RenderQualityCheck]

"""Audio-energy driven mouth cue generation models."""
from pydantic import BaseModel, Field, model_validator


class LipSyncRequest(BaseModel):
    audio_url: str = Field(pattern=r"^/media/audio/[A-Za-z0-9_.-]+\.mp3$")
    open_mouth_image: str = Field(min_length=1, max_length=180)
    closed_mouth_image: str = Field(min_length=1, max_length=180)
    x: float = Field(default=0, ge=-640, le=640)
    y: float = Field(default=0, ge=-360, le=360)
    z_index: int = Field(default=60, ge=-100, le=100)
    start_offset_seconds: float = Field(default=0, ge=0, le=600, description="Absolute episode timeline offset for this speech clip.")
    sample_window_ms: int = Field(default=80, ge=40, le=200)
    sensitivity: float = Field(default=0.035, ge=0.005, le=0.5)
    min_cue_ms: int = Field(default=100, ge=40, le=500)

    @model_validator(mode="after")
    def validate_filenames(self):
        for name in (self.open_mouth_image, self.closed_mouth_image):
            if "/" in name or "\\" in name or name in {".", ".."}:
                raise ValueError("Mouth overlay names must be filenames inside media/assets.")
        return self


class LipSyncCue(BaseModel):
    kind: str = "mouth"
    image_name: str
    start_time: float
    end_time: float
    x: float
    y: float
    z_index: int


class LipSyncResponse(BaseModel):
    audio_url: str
    duration_seconds: float
    cue_count: int
    method: str
    cues: list[LipSyncCue]
    note: str


class AlignedSpeechLipSyncRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    voice_id: str = Field(min_length=1, max_length=120)
    model_id: str = Field(default="eleven_multilingual_v2", min_length=1, max_length=120)
    output_format: str = Field(default="mp3_44100_128", pattern=r"^mp3_\d+_\d+$")
    viseme_images: dict[str, str] = Field(description="Transparent PNG filenames keyed by rest, open, wide, round, closed and teeth.")
    x: float = Field(default=0, ge=-640, le=640)
    y: float = Field(default=0, ge=-360, le=360)
    z_index: int = Field(default=60, ge=-100, le=100)
    start_offset_seconds: float = Field(default=0, ge=0, le=600)
    min_viseme_duration_ms: int = Field(default=45, ge=20, le=150, description="Merge very short aligned viseme runs into an adjacent mouth shape to reduce flicker.")

    @model_validator(mode="after")
    def validate_viseme_assets(self):
        required = {"rest", "open", "wide", "round", "closed", "teeth"}
        if set(self.viseme_images) != required:
            raise ValueError(f"viseme_images must contain exactly: {', '.join(sorted(required))}")
        for name in self.viseme_images.values():
            if "/" in name or "\\" in name or name in {".", ".."}:
                raise ValueError("Viseme artwork values must be filenames inside media/assets.")
        return self


class AlignedSpeechLipSyncResponse(BaseModel):
    audio_url: str
    duration_seconds: float
    cue_count: int
    cues: list[LipSyncCue]
    method: str
    note: str

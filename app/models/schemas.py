from typing import Literal
from pydantic import BaseModel, Field, field_validator

class RenderRequest(BaseModel):
    prompt: str = Field(min_length=8, max_length=4000)
    duration_seconds: int = Field(default=8, ge=3, le=30)

class Character(BaseModel):
    name: str = 'Milo'
    x: float = Field(default=0.5, ge=0.1, le=0.9)
    shirt_color: str = '#F2A65A'
    emotion: Literal['happy', 'neutral', 'surprised'] = 'happy'

class Scene(BaseModel):
    narration: str = Field(default='', max_length=1200)
    caption: str = ''
    background: str = '#DCEAF7'
    character: Character = Field(default_factory=Character)

class AnimationSpec(BaseModel):
    title: str = 'My animation'
    width: int = 720
    height: int = 1280
    fps: int = Field(default=20, ge=12, le=30)
    duration_seconds: int = Field(default=8, ge=3, le=30)
    scenes: list[Scene] = Field(min_length=1, max_length=8)

    @field_validator('width', 'height')
    @classmethod
    def valid_dimensions(cls, value: int) -> int:
        if value < 320 or value > 1920 or value % 8:
            raise ValueError('Dimensions must be 320..1920 and divisible by 8')
        return value

class RenderResponse(BaseModel):
    title: str
    media_url: str
    duration_seconds: int
    scene_count: int

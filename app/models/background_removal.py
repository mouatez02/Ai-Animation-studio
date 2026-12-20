from pydantic import BaseModel, Field


class BackgroundRemovalRequest(BaseModel):
    image_name: str = Field(min_length=1, max_length=180)


class BackgroundRemovalResponse(BaseModel):
    source_image: str
    file_url: str
    preview_url: str
    width: int
    height: int
    has_transparency: bool = True
    background_removed: bool = True
    provider: str = "rembg-local"

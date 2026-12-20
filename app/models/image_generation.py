from typing import Any
from pydantic import BaseModel, Field


class ImageGenerationRequest(BaseModel):
    prompt: str = Field(min_length=3, max_length=4000)
    negative_prompt: str = Field(default="", max_length=2000)
    workflow: dict[str, Any] = Field(description="ComfyUI API-format workflow JSON.")
    positive_node_id: str = Field(min_length=1, max_length=40)
    negative_node_id: str | None = Field(default=None, max_length=40)
    positive_input: str = Field(default="text", min_length=1, max_length=40)
    negative_input: str = Field(default="text", min_length=1, max_length=40)
    asset_id: str = Field(default="generated-image", min_length=1, max_length=100)
    server_url: str = Field(default="http://127.0.0.1:8188", max_length=300)
    timeout_seconds: int = Field(default=180, ge=15, le=600)


class ImageGenerationResponse(BaseModel):
    provider: str = "ComfyUI"
    prompt_id: str
    asset_id: str
    file_url: str
    preview_url: str
    width: int
    height: int
    has_transparency: bool
    background_removed: bool = False
    processing_notes: list[str] = Field(default_factory=list)

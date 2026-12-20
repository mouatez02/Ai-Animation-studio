import pytest

from app.models.image_generation import ImageGenerationRequest
from app.services.image_generation import _patch_workflow


def test_patch_workflow_replaces_positive_and_negative_prompts():
    request = ImageGenerationRequest(
        prompt="A cartoon fox in a forest",
        negative_prompt="watermark",
        workflow={
            "10": {"class_type": "CLIPTextEncode", "inputs": {"text": "old positive"}},
            "11": {"class_type": "CLIPTextEncode", "inputs": {"text": "old negative"}},
        },
        positive_node_id="10",
        negative_node_id="11",
    )

    result = _patch_workflow(request)

    assert result["10"]["inputs"]["text"] == "A cartoon fox in a forest"
    assert result["11"]["inputs"]["text"] == "watermark"
    assert request.workflow["10"]["inputs"]["text"] == "old positive"


def test_patch_workflow_rejects_missing_prompt_node():
    request = ImageGenerationRequest(
        prompt="A cartoon fox",
        workflow={"10": {"inputs": {"text": "old"}}},
        positive_node_id="99",
    )

    with pytest.raises(ValueError, match="not found"):
        _patch_workflow(request)


def test_patch_workflow_rejects_missing_text_input():
    request = ImageGenerationRequest(
        prompt="A cartoon fox",
        workflow={"10": {"inputs": {"clip": ["1", 0]}}},
        positive_node_id="10",
    )

    with pytest.raises(ValueError, match="Input 'text'"):
        _patch_workflow(request)

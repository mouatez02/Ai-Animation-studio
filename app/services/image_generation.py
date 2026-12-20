"""Local ComfyUI image-generation adapter using its HTTP API."""
import asyncio
from copy import deepcopy
from io import BytesIO
from urllib.parse import urljoin

import httpx

from app.models.image_generation import ImageGenerationRequest
from app.services.asset_processor import prepare_image_asset


def _patch_workflow(request: ImageGenerationRequest) -> dict:
    workflow = deepcopy(request.workflow)
    positive_id = request.positive_node_id
    if positive_id not in workflow:
        raise ValueError(f"Positive prompt node '{positive_id}' was not found in the workflow.")
    positive_node = workflow[positive_id]
    if not isinstance(positive_node, dict) or not isinstance(positive_node.get("inputs"), dict):
        raise ValueError("Positive prompt node must contain an inputs object.")
    if request.positive_input not in positive_node["inputs"]:
        raise ValueError(f"Input '{request.positive_input}' was not found on positive prompt node.")
    positive_node["inputs"][request.positive_input] = request.prompt

    if request.negative_node_id:
        negative_id = request.negative_node_id
        if negative_id not in workflow:
            raise ValueError(f"Negative prompt node '{negative_id}' was not found in the workflow.")
        negative_node = workflow[negative_id]
        if not isinstance(negative_node, dict) or not isinstance(negative_node.get("inputs"), dict):
            raise ValueError("Negative prompt node must contain an inputs object.")
        if request.negative_input not in negative_node["inputs"]:
            raise ValueError(f"Negative input '{request.negative_input}' was not found on its node.")
        negative_node["inputs"][request.negative_input] = request.negative_prompt
    return workflow


async def generate_image(request: ImageGenerationRequest) -> dict:
    base_url = request.server_url.rstrip("/") + "/"
    workflow = _patch_workflow(request)
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, read=30.0)) as client:
            submitted = await client.post(urljoin(base_url, "prompt"), json={"prompt": workflow})
            submitted.raise_for_status()
            prompt_id = submitted.json().get("prompt_id")
            if not prompt_id:
                raise RuntimeError("ComfyUI did not return a prompt_id.")

            deadline = asyncio.get_running_loop().time() + request.timeout_seconds
            history = None
            while asyncio.get_running_loop().time() < deadline:
                response = await client.get(urljoin(base_url, f"history/{prompt_id}"))
                response.raise_for_status()
                history = response.json().get(prompt_id)
                if history and history.get("outputs"):
                    break
                await asyncio.sleep(1.0)
            else:
                raise RuntimeError("ComfyUI image generation timed out.")

            images = []
            for node_output in history.get("outputs", {}).values():
                images.extend(node_output.get("images", []))
            if not images:
                raise RuntimeError("ComfyUI completed but returned no image output.")
            image_info = images[0]
            view_response = await client.get(
                urljoin(base_url, "view"),
                params={
                    "filename": image_info["filename"],
                    "subfolder": image_info.get("subfolder", ""),
                    "type": image_info.get("type", "output"),
                },
            )
            view_response.raise_for_status()
            asset = prepare_image_asset(view_response.content, request.asset_id)
            return {"provider": "ComfyUI", "prompt_id": prompt_id, **asset}
    except httpx.ConnectError as exc:
        raise RuntimeError(
            "Cannot connect to ComfyUI. Start ComfyUI and check the configured server URL."
        ) from exc
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(f"ComfyUI returned HTTP {exc.response.status_code}. Check its console and workflow.") from exc
    except httpx.RequestError as exc:
        raise RuntimeError(f"ComfyUI request failed: {exc.__class__.__name__}.") from exc

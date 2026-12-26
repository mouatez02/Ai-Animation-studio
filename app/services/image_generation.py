"""Local ComfyUI image-generation adapter using its HTTP API."""
import asyncio
from copy import deepcopy
from uuid import uuid4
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


async def _delete_queued_prompt(client: httpx.AsyncClient, base_url: str, prompt_id: str) -> None:
    """Remove only this prompt from ComfyUI's pending queue; never interrupt global execution."""
    response = await client.post(
        urljoin(base_url, "queue"),
        json={"delete": [prompt_id]},
    )
    response.raise_for_status()


async def _delete_queued_client_prompts(
    client: httpx.AsyncClient, base_url: str, client_id: str
) -> None:
    """Find and remove only pending prompts submitted by this client instance."""
    response = await client.get(urljoin(base_url, "queue"))
    response.raise_for_status()
    pending = response.json().get("queue_pending", [])
    prompt_ids = []
    for entry in pending:
        # ComfyUI queue entries are [number, prompt_id, prompt, extra_data, outputs].
        if (
            isinstance(entry, list)
            and len(entry) > 3
            and isinstance(entry[1], str)
            and isinstance(entry[3], dict)
            and entry[3].get("client_id") == client_id
        ):
            prompt_ids.append(entry[1])
    if prompt_ids:
        response = await client.post(
            urljoin(base_url, "queue"),
            json={"delete": prompt_ids},
        )
        response.raise_for_status()


async def generate_image(request: ImageGenerationRequest) -> dict:
    base_url = request.server_url.rstrip("/") + "/"
    workflow = _patch_workflow(request)
    client_id = str(uuid4())
    prompt_id = None
    submission_started = False
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, read=30.0)) as client:
            submission_started = True
            submitted = await client.post(
                urljoin(base_url, "prompt"),
                json={"prompt": workflow, "client_id": client_id},
            )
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
                # A timed-out prompt may still be waiting in the ComfyUI queue.
                # Delete only this prompt; never use the global /interrupt endpoint.
                try:
                    await _delete_queued_prompt(client, base_url, prompt_id)
                except Exception:
                    # Preserve the timeout as the primary failure if queue cleanup fails.
                    pass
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
    except asyncio.CancelledError:
        # ComfyUI's /interrupt endpoint is global and can stop another user's job.
        # /queue delete targets only this prompt, and only while it is still queued.
        try:
            if submission_started:
                async def cleanup_remote_queue() -> None:
                    # The request client has exited its context by this point.
                    async with httpx.AsyncClient(
                        timeout=httpx.Timeout(10.0, read=10.0)
                    ) as cleanup_client:
                        if prompt_id:
                            await _delete_queued_prompt(
                                cleanup_client, base_url, prompt_id
                            )
                        else:
                            # Submission may have reached ComfyUI without returning its ID.
                            await _delete_queued_client_prompts(
                                cleanup_client, base_url, client_id
                            )

                await asyncio.shield(cleanup_remote_queue())
        except Exception:
            # Preserve cancellation; a prompt already running cannot be safely interrupted globally.
            pass
        raise
    except httpx.ConnectError as exc:
        raise RuntimeError(
            "Cannot connect to ComfyUI. Start ComfyUI and check the configured server URL."
        ) from exc
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(f"ComfyUI returned HTTP {exc.response.status_code}. Check its console and workflow.") from exc
    except httpx.RequestError as exc:
        raise RuntimeError(f"ComfyUI request failed: {exc.__class__.__name__}.") from exc

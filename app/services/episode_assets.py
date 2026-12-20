"""Generate reusable character/location art for a complete episode asset pack."""
import asyncio

from app.models.assets import EpisodeAssetPack
from app.models.image_generation import ImageGenerationRequest
from app.models.episode_assets import (
    EpisodeAssetGenerationRequest,
    EpisodeAssetGenerationResponse,
    GeneratedEpisodeAsset,
    GeneratedShotAssetLinks,
)
from app.models.production import EpisodePlan
from app.services.asset_planner import build_asset_pack
from app.services.image_generation import generate_image


async def generate_episode_asset_pack(
    request: EpisodeAssetGenerationRequest,
) -> EpisodeAssetGenerationResponse:
    pack: EpisodeAssetPack = build_asset_pack(request.plan)
    assets = list(pack.characters)
    if request.include_locations:
        assets.extend(pack.locations)

    semaphore = asyncio.Semaphore(2)

    async def generate_one(asset):
        image_request = ImageGenerationRequest(
            prompt=asset.generation_prompt,
            negative_prompt="text, lettering, watermark, blurry, low quality, inconsistent design",
            workflow=request.workflow,
            positive_node_id=request.positive_node_id,
            negative_node_id=request.negative_node_id,
            positive_input=request.positive_input,
            negative_input=request.negative_input,
            asset_id=asset.id,
            server_url=request.server_url,
            timeout_seconds=request.timeout_seconds,
        )
        async with semaphore:
            result = await generate_image(image_request)
        return asset, result

    results = await asyncio.gather(*(generate_one(asset) for asset in assets), return_exceptions=True)
    generated: dict[str, GeneratedEpisodeAsset] = {}
    failures: list[str] = []
    for asset, result in zip(assets, results):
        if isinstance(result, BaseException):
            failures.append(f"{asset.id}: {str(result)}")
            continue
        _, image = result
        generated[asset.id] = GeneratedEpisodeAsset(
            asset_id=asset.id,
            name=asset.name,
            kind=asset.kind,
            prompt_id=image["prompt_id"],
            file_url=image["file_url"],
            preview_url=image["preview_url"],
            width=image["width"],
            height=image["height"],
            continuity_notes=asset.continuity_notes,
        )

    shot_links: list[GeneratedShotAssetLinks] = []
    for brief in pack.shot_briefs:
        linked = [generated[asset_id] for asset_id in brief.asset_ids if asset_id in generated]
        shot_links.append(GeneratedShotAssetLinks(
            shot_id=brief.shot_id,
            asset_ids=[item.asset_id for item in linked],
            file_urls=[item.file_url for item in linked],
            composition_prompt=brief.composition_prompt,
        ))

    response = EpisodeAssetGenerationResponse(
        episode_title=pack.episode_title,
        generated_assets=list(generated.values()),
        shot_assets=shot_links,
        generated_count=len(generated),
    )
    if failures:
        response.generated_assets  # retain partial successes for callers
        raise RuntimeError(
            "Some episode assets could not be generated: " + "; ".join(failures)
            + f". Successfully generated {len(generated)} of {len(assets)} assets."
        )
    return response

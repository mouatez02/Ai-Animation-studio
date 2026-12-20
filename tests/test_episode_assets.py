import asyncio

from app.models.episode_assets import EpisodeAssetGenerationRequest
from app.models.production import EpisodePlan
from app.services import episode_assets


@pytest.mark.asyncio
def test_generate_episode_asset_pack_links_assets_to_shots(monkeypatch):
    plan = EpisodePlan(
        title="Forest meeting",
        target_duration_seconds=20,
        visual_style="stylized 2D cartoon",
        characters=[
            {
                "id": "fox",
                "name": "Fox",
                "appearance_prompt": "An orange fox with a blue scarf and large friendly eyes.",
            }
        ],
        shots=[
            {
                "id": "shot-1",
                "location": "Forest clearing",
                "visual_prompt": "The fox enters a sunny forest clearing.",
                "character_ids": ["fox"],
            }
        ],
    )

    async def fake_generate(request):
        return {
            "provider": "ComfyUI",
            "prompt_id": "prompt-" + request.asset_id,
            "asset_id": request.asset_id,
            "file_url": "/media/assets/" + request.asset_id + ".png",
            "preview_url": "/media/assets/" + request.asset_id + "-preview.png",
            "width": 1024,
            "height": 1024,
            "has_transparency": False,
            "background_removed": False,
            "processing_notes": [],
        }

    monkeypatch.setattr(episode_assets, "generate_image", fake_generate)
    request = EpisodeAssetGenerationRequest(
        plan=plan,
        workflow={"1": {"inputs": {"text": "placeholder"}}},
        positive_node_id="1",
    )

    result = asyncio.run(episode_assets.generate_episode_asset_pack(request))

    assert result.generated_count == 2
    assert result.failures == []
    shot = result.shot_assets[0]
    assert shot.shot_id == "shot-1"
    assert set(shot.asset_ids) == {"character-fox", "location-forest-clearing"}
    assert len(shot.file_urls) == 2


@pytest.mark.asyncio
def test_generate_episode_asset_pack_keeps_partial_success(monkeypatch):
    plan = EpisodePlan(
        title="Forest meeting",
        target_duration_seconds=20,
        visual_style="stylized 2D cartoon",
        characters=[
            {
                "id": "fox",
                "name": "Fox",
                "appearance_prompt": "An orange fox with a blue scarf and large friendly eyes.",
            }
        ],
        shots=[
            {
                "id": "shot-1",
                "location": "Forest clearing",
                "visual_prompt": "The fox enters a sunny forest clearing.",
                "character_ids": ["fox"],
            }
        ],
    )

    async def fake_generate(request):
        if request.asset_id.startswith("location-"):
            raise RuntimeError("generation failed")
        return {
            "prompt_id": "prompt-character",
            "file_url": "/media/assets/character.png",
            "preview_url": "/media/assets/character-preview.png",
            "width": 1024,
            "height": 1024,
            "has_transparency": False,
        }

    monkeypatch.setattr(episode_assets, "generate_image", fake_generate)
    request = EpisodeAssetGenerationRequest(
        plan=plan,
        workflow={"1": {"inputs": {"text": "placeholder"}}},
        positive_node_id="1",
    )

    result = asyncio.run(episode_assets.generate_episode_asset_pack(request))

    assert result.generated_count == 1
    assert len(result.failures) == 1
    assert result.shot_assets[0].asset_ids == ["character-fox"]

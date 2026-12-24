import asyncio

import pytest

from app.models.episode_assets import EpisodeAssetGenerationRequest
from app.models.production import EpisodePlan
from app.services import episode_assets, media_storage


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



def test_generate_episode_asset_pack_cancellation_cleans_completed_outputs_and_preserves_user_files(
    monkeypatch, tmp_path
):
    asset_dir = tmp_path / "assets"
    asset_dir.mkdir()
    preserved = asset_dir / "unrelated.png"
    preserved.write_bytes(b"keep")
    generated_file = asset_dir / "character.png"
    generated_preview = asset_dir / "character-preview.png"
    completed = asyncio.Event()
    never_finish = asyncio.Event()

    plan = EpisodePlan(
        title="Cancellation cleanup",
        target_duration_seconds=20,
        visual_style="stylized 2D cartoon",
        characters=[{
            "id": "fox",
            "name": "Fox",
            "appearance_prompt": "An orange fox.",
        }],
        shots=[{
            "id": "shot-1",
            "location": "Forest clearing",
            "visual_prompt": "The fox waits in a forest.",
            "character_ids": ["fox"],
        }],
    )

    async def fake_generate(request):
        if request.asset_id.startswith("character-"):
            generated_file.write_bytes(b"generated")
            generated_preview.write_bytes(b"preview")
            completed.set()
            return {
                "prompt_id": "prompt-character",
                "file_url": "/media/assets/character.png",
                "preview_url": "/media/assets/character-preview.png",
                "width": 1024,
                "height": 1024,
            }
        await never_finish.wait()
        raise AssertionError("cancelled asset generation must not complete")

    monkeypatch.setattr(episode_assets, "generate_image", fake_generate)
    monkeypatch.setattr(
        episode_assets,
        "cleanup_generated_images",
        lambda urls, directory: media_storage.cleanup_generated_images(urls, asset_dir),
    )
    request = EpisodeAssetGenerationRequest(
        plan=plan,
        workflow={"1": {"inputs": {"text": "placeholder"}}},
        positive_node_id="1",
    )

    async def run_and_cancel():
        task = asyncio.create_task(episode_assets.generate_episode_asset_pack(request))
        await asyncio.wait_for(completed.wait(), timeout=1)
        # Let the completed worker register its returned file URLs.
        await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(run_and_cancel())

    assert not generated_file.exists()
    assert not generated_preview.exists()
    assert preserved.read_bytes() == b"keep"
    assert sorted(path.name for path in asset_dir.iterdir()) == ["unrelated.png"]


def test_cancellation_waits_for_workers_before_cleaning_late_outputs(monkeypatch, tmp_path):
    asset_dir = tmp_path / "assets"
    asset_dir.mkdir()
    late_file = asset_dir / "late-location.png"
    late_preview = asset_dir / "late-location-preview.png"
    character_file = asset_dir / "character.png"
    character_preview = asset_dir / "character-preview.png"
    character_done = asyncio.Event()
    location_started = asyncio.Event()
    location_cancelled = asyncio.Event()
    finish_location_cleanup = asyncio.Event()

    plan = EpisodePlan(
        title="Late cancellation output",
        target_duration_seconds=20,
        visual_style="stylized 2D cartoon",
        characters=[{
            "id": "fox",
            "name": "Fox",
            "appearance_prompt": "An orange fox.",
        }],
        shots=[{
            "id": "shot-1",
            "location": "Forest clearing",
            "visual_prompt": "The fox waits in a forest.",
            "character_ids": ["fox"],
        }],
    )

    async def fake_generate(request):
        if request.asset_id.startswith("character-"):
            character_file.write_bytes(b"character")
            character_preview.write_bytes(b"character preview")
            character_done.set()
            return {
                "prompt_id": "character-prompt",
                "file_url": "/media/assets/character.png",
                "preview_url": "/media/assets/character-preview.png",
                "width": 1024,
                "height": 1024,
            }
        location_started.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            # Simulate a worker finishing cancellation cleanup and returning
            # an output that must be registered before the parent cleans files.
            location_cancelled.set()
            await finish_location_cleanup.wait()
            late_file.write_bytes(b"late output")
            late_preview.write_bytes(b"late preview")
            return {
                "prompt_id": "location-prompt",
                "file_url": "/media/assets/late-location.png",
                "preview_url": "/media/assets/late-location-preview.png",
                "width": 1024,
                "height": 1024,
            }

    monkeypatch.setattr(episode_assets, "generate_image", fake_generate)
    monkeypatch.setattr(
        episode_assets,
        "cleanup_generated_images",
        lambda urls, directory: media_storage.cleanup_generated_images(urls, asset_dir),
    )
    request = EpisodeAssetGenerationRequest(
        plan=plan,
        workflow={"1": {"inputs": {"text": "placeholder"}}},
        positive_node_id="1",
    )

    async def run_and_cancel():
        task = asyncio.create_task(episode_assets.generate_episode_asset_pack(request))
        await asyncio.wait_for(character_done.wait(), timeout=1)
        await asyncio.wait_for(location_started.wait(), timeout=1)
        task.cancel()
        await asyncio.wait_for(location_cancelled.wait(), timeout=1)
        assert not task.done()
        finish_location_cleanup.set()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(run_and_cancel())

    assert not character_file.exists()
    assert not character_preview.exists()
    assert not late_file.exists()
    assert not late_preview.exists()

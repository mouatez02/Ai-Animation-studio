import asyncio
from types import SimpleNamespace

import pytest

from app.models.episode_assets import EpisodeAssetGenerationResponse
from app.models.full_episode import FullEpisodeProductionRequest
from app.models.production import EpisodePlan, EpisodeRequest
from app.services import full_episode


def _request():
    return FullEpisodeProductionRequest(
        episode=EpisodeRequest(
            brief="A curious robot helps a lost child find the way home.",
            target_duration_seconds=15,
            language="en",
        ),
        workflow={"1": {"class_type": "CheckpointLoaderSimple", "inputs": {}}},
        positive_node_id="2",
        narrator_voice_id="narrator-voice",
        voice_assignments={"robot": "robot-voice"},
        fps=60,
        width=1080,
        height=1920,
    )


def _plan():
    return EpisodePlan(
        title="The Helpful Robot",
        logline="A helpful robot guides a lost child home.",
        target_duration_seconds=15,
        visual_style="stylized 2D cartoon",
        characters=[{
            "id": "robot",
            "name": "Robot",
            "role": "Helpful guide",
            "appearance_prompt": "A friendly blue cartoon robot with expressive eyes.",
        }],
        shots=[{
            "id": "shot-1",
            "visual_prompt": "The robot meets a lost child on a quiet street.",
            "action": "The robot waves and offers help.",
            "character_ids": ["robot"],
            "duration_hint_seconds": 15,
            "dialogue": [{"character_id": "robot", "text": "I can help you find your way."}],
            "captions": [],
        }],
    )


def _assets():
    return EpisodeAssetGenerationResponse(
        episode_title="The Helpful Robot",
        generated_count=2,
        shot_assets=[],
        generated_assets=[
            {
                "asset_id": "character-robot",
                "name": "Robot",
                "kind": "character",
                "prompt_id": "prompt-robot",
                "file_url": "/media/assets/robot.png",
                "preview_url": "/media/assets/robot-preview.png",
                "width": 1024,
                "height": 1024,
            },
            {
                "asset_id": "location-street",
                "name": "Street",
                "kind": "location",
                "prompt_id": "prompt-street",
                "file_url": "/media/assets/street.png",
                "preview_url": "/media/assets/street-preview.png",
                "width": 1280,
                "height": 720,
            },
        ],
    )


def test_full_episode_pipeline_runs_all_stages_and_returns_delivery(monkeypatch):
    calls = []
    quality_requests = []
    plan = _plan()
    assets = _assets()
    audio = {
        "audio_url": "/media/audio/episode.mp3",
        "voice_track_count": 2,
        "sound_effect_count": 3,
        "character_lip_sync_cues": {"robot": []},
        "post_synthesis_speech_check": {"passed": True, "speech_track_count": 2, "issues": []},
        "pre_mix_track_balance_check": {"passed": True, "available": True, "issues": []},
        "post_mix_audio_check": {"passed": True, "available": True, "issues": []},
    }
    shot = SimpleNamespace(
        shot_id="shot-1",
        video_url="/media/renders/shot-1.mp4",
        duration_seconds=15,
    )

    async def plan_episode(_self, _episode):
        calls.append("plan")
        return plan

    async def generate_assets(_request):
        calls.append("assets")
        return assets

    def remove_background(name):
        calls.append(("cutout", name))
        return {"file_url": "/media/assets/robot-cutout.png"}

    def visual_qc(*_args):
        calls.append("visual_qc")
        return {"passed": True, "failures": []}

    def composition_qc(*_args):
        calls.append("composition_qc")
        return {"passed": True, "failures": []}

    async def produce_audio(*_args, **_kwargs):
        calls.append("audio")
        return audio

    def render_shots(_request):
        calls.append("shots")
        return SimpleNamespace(rendered_count=1, rendered_shots=[shot], failures=[])

    async def assemble(_request):
        calls.append("assemble")
        return {
            "video_url": "/media/renders/final.mp4",
            "subtitle_url": "/media/captions/final.srt",
            "duration_seconds": 15,
            "resolution": "1080x1920",
        }

    def inspect(request):
        calls.append("final_qc")
        quality_requests.append(request)
        return {"passed": True, "checks": []}

    monkeypatch.setattr(full_episode.EpisodeProductionAgent, "plan", plan_episode)
    monkeypatch.setattr(full_episode, "inspect_episode_plan_integrity", lambda _plan: (calls.append("plan_integrity") or {"passed": True, "issues": []}))
    monkeypatch.setattr(full_episode, "inspect_episode_audio_preflight", lambda _plan, _voices, _narrator: (calls.append("audio_preflight") or {"passed": True, "issues": []}))
    monkeypatch.setattr(full_episode, "inspect_episode_speech_continuity", lambda _plan, _voices, _narrator: (calls.append("speech_continuity") or {"passed": True, "issues": [], "warning_count": 0}))
    monkeypatch.setattr(full_episode, "generate_episode_asset_pack", generate_assets)
    monkeypatch.setattr(full_episode, "remove_image_background", remove_background)
    monkeypatch.setattr(full_episode, "inspect_episode_visual_assets", visual_qc)
    monkeypatch.setattr(full_episode, "inspect_shot_composition", composition_qc)
    monkeypatch.setattr(full_episode, "produce_episode_audio_with_lipsync", produce_audio)
    monkeypatch.setattr(full_episode, "render_episode_shots", render_shots)
    monkeypatch.setattr(full_episode, "render_episode_async", assemble)
    monkeypatch.setattr(full_episode, "inspect_render", inspect)

    result = asyncio.run(full_episode.produce_episode(_request()))

    assert calls == [
        "plan",
        "plan_integrity",
        "audio_preflight",
        "speech_continuity",
        "assets",
        ("cutout", "robot.png"),
        "visual_qc",
        "composition_qc",
        "audio",
        "shots",
        "assemble",
        "final_qc",
    ]
    assert result["video_url"] == "/media/renders/final.mp4"
    assert result["subtitle_url"] == "/media/captions/final.srt"
    assert result["shots_rendered"] == 1
    assert result["sound_effect_count"] == 3
    assert result["plan_integrity_check"]["passed"] is True
    assert result["audio_preflight_check"]["passed"] is True
    assert result["speech_continuity_check"]["passed"] is True
    assert result["post_synthesis_speech_check"]["passed"] is True
    assert _request().fps == 60
    assert _request().width == 1080
    assert _request().height == 1920
    assert quality_requests[0].expected_fps == 60
    assert quality_requests[0].expected_width == 1080
    assert quality_requests[0].expected_height == 1920


def test_full_episode_stops_before_render_when_visual_qc_fails(monkeypatch):
    async def plan_episode(_self, _episode):
        return _plan()

    async def generate_assets(_request):
        return _assets()

    monkeypatch.setattr(full_episode.EpisodeProductionAgent, "plan", plan_episode)
    monkeypatch.setattr(full_episode, "generate_episode_asset_pack", generate_assets)
    monkeypatch.setattr(
        full_episode,
        "remove_image_background",
        lambda _name: {"file_url": "/media/assets/robot-cutout.png"},
    )
    monkeypatch.setattr(
        full_episode,
        "inspect_episode_visual_assets",
        lambda *_args: {"passed": False, "failures": ["character cutout is invalid"]},
    )

    async def should_not_run(*_args, **_kwargs):
        pytest.fail("Audio production must not start after visual QC failure.")

    monkeypatch.setattr(full_episode, "produce_episode_audio_with_lipsync", should_not_run)

    with pytest.raises(RuntimeError, match="Pre-render visual asset QC failed"):
        asyncio.run(full_episode.produce_episode(_request()))


def test_full_episode_stops_before_asset_generation_when_plan_integrity_fails(monkeypatch):
    async def plan_episode(_self, _episode):
        return _plan()

    monkeypatch.setattr(full_episode.EpisodeProductionAgent, "plan", plan_episode)
    monkeypatch.setattr(
        full_episode,
        "inspect_episode_plan_integrity",
        lambda _plan: {
            "passed": False,
            "issues": [{
                "code": "dialogue_speaker_not_staged",
                "severity": "error",
                "message": "Dialogue speaker 'ghost' is not staged.",
            }],
        },
    )

    async def should_not_generate_assets(*_args, **_kwargs):
        pytest.fail("Asset generation must not start after plan integrity failure.")

    monkeypatch.setattr(full_episode, "generate_episode_asset_pack", should_not_generate_assets)

    with pytest.raises(RuntimeError, match="Episode plan integrity preflight failed.*dialogue_speaker_not_staged"):
        asyncio.run(full_episode.produce_episode(_request()))


def test_full_episode_stops_before_asset_generation_when_character_voice_is_missing(monkeypatch):
    async def plan_episode(_self, _episode):
        return _plan()

    request = _request()
    request.voice_assignments = {}
    monkeypatch.setattr(full_episode.EpisodeProductionAgent, "plan", plan_episode)

    async def should_not_generate_assets(*_args, **_kwargs):
        pytest.fail("Asset generation must not start when a dialogue voice is missing.")

    monkeypatch.setattr(full_episode, "generate_episode_asset_pack", should_not_generate_assets)

    with pytest.raises(RuntimeError, match="Episode audio preflight failed.*missing_character_voice"):
        asyncio.run(full_episode.produce_episode(request))



def test_full_episode_stops_before_asset_generation_when_speech_continuity_fails(monkeypatch):
    async def plan_episode(_self, _episode):
        return _plan()

    monkeypatch.setattr(full_episode.EpisodeProductionAgent, "plan", plan_episode)
    monkeypatch.setattr(
        full_episode,
        "inspect_episode_speech_continuity",
        lambda *_args: {
            "passed": False,
            "issues": [{
                "code": "duplicate_same_speaker_start",
                "severity": "error",
                "message": "One character has multiple dialogue lines starting at the same instant.",
            }],
        },
    )

    async def should_not_generate_assets(*_args, **_kwargs):
        pytest.fail("Asset generation must not start after speech continuity failure.")

    monkeypatch.setattr(full_episode, "generate_episode_asset_pack", should_not_generate_assets)

    with pytest.raises(RuntimeError, match="Episode speech continuity preflight failed.*duplicate_same_speaker_start"):
        asyncio.run(full_episode.produce_episode(_request()))


def test_partial_shot_cleanup_removes_only_owned_render_files(tmp_path):
    from types import SimpleNamespace

    render_dir = tmp_path / "renders"
    render_dir.mkdir()
    owned = render_dir / "shot-owned.mp4"
    unrelated = render_dir / "keep-me.mp4"
    owned.write_bytes(b"partial")
    unrelated.write_bytes(b"unrelated")
    outside = tmp_path / "outside.mp4"
    outside.write_bytes(b"outside")

    full_episode._cleanup_rendered_shots(
        [
            SimpleNamespace(video_url="/media/renders/shot-owned.mp4"),
            SimpleNamespace(video_url="/media/renders/../outside.mp4"),
            SimpleNamespace(video_url="/media/audio/not-a-render.mp4"),
            SimpleNamespace(video_url="https://example.invalid/keep.mp4"),
        ],
        render_dir,
    )

    assert not owned.exists()
    assert unrelated.exists()
    assert outside.exists()


def test_partial_shot_cleanup_does_not_follow_symlinks(tmp_path):
    from types import SimpleNamespace

    render_dir = tmp_path / "renders"
    render_dir.mkdir()
    target = render_dir / "keep-target.mp4"
    target.write_bytes(b"unrelated")
    link = render_dir / "shot-link.mp4"
    try:
        link.symlink_to(target)
    except (NotImplementedError, OSError):
        pytest.skip("Symlinks are not available on this platform.")

    full_episode._cleanup_rendered_shots(
        [SimpleNamespace(video_url="/media/renders/shot-link.mp4")],
        render_dir,
    )

    assert target.read_bytes() == b"unrelated"
    assert link.is_symlink()


def test_final_episode_cleanup_removes_only_owned_video_and_subtitle(tmp_path):
    render_dir = tmp_path / "renders"
    captions_dir = tmp_path / "captions"
    render_dir.mkdir()
    captions_dir.mkdir()
    owned_video = render_dir / "episode-owned.mp4"
    owned_subtitle = captions_dir / "episode-owned.srt"
    unrelated_video = render_dir / "keep.mp4"
    unrelated_subtitle = captions_dir / "keep.srt"
    for path in (owned_video, owned_subtitle, unrelated_video, unrelated_subtitle):
        path.write_bytes(b"artifact")

    full_episode._cleanup_final_episode_outputs(
        {
            "video_url": "/media/renders/episode-owned.mp4",
            "subtitle_url": "/media/captions/episode-owned.srt",
        },
        tmp_path,
    )

    assert not owned_video.exists()
    assert not owned_subtitle.exists()
    assert unrelated_video.exists()
    assert unrelated_subtitle.exists()


def test_final_episode_cleanup_rejects_traversal_and_symlinks(tmp_path):
    render_dir = tmp_path / "renders"
    captions_dir = tmp_path / "captions"
    render_dir.mkdir()
    captions_dir.mkdir()
    outside_video = tmp_path / "outside.mp4"
    outside_subtitle = tmp_path / "outside.srt"
    outside_video.write_bytes(b"keep")
    outside_subtitle.write_bytes(b"keep")
    link = render_dir / "linked.mp4"
    try:
        link.symlink_to(outside_video)
    except (NotImplementedError, OSError):
        pytest.skip("Symlinks are not available on this platform.")

    full_episode._cleanup_final_episode_outputs(
        {
            "video_url": "/media/renders/../outside.mp4",
            "subtitle_url": "/media/captions/../outside.srt",
        },
        tmp_path,
    )
    full_episode._cleanup_final_episode_outputs(
        {"video_url": "/media/renders/linked.mp4"}, tmp_path
    )

    assert outside_video.read_bytes() == b"keep"
    assert outside_subtitle.read_bytes() == b"keep"
    assert link.is_symlink()


def test_full_episode_cleans_generated_audio_and_partial_shots_after_shot_failure(monkeypatch, tmp_path):
    plan = _plan()
    audio_dir = tmp_path / "audio"
    render_dir = tmp_path / "renders"
    assets_dir = tmp_path / "assets"
    audio_dir.mkdir()
    render_dir.mkdir()
    assets_dir.mkdir()
    owned = [audio_dir / name for name in ("voice-owned.mp3", "sfx-owned.mp3", "mix-owned.mp3")]
    unrelated = audio_dir / "user-track.mp3"
    partial_shot = render_dir / "shot-partial.mp4"
    generated_visuals = [
        assets_dir / name
        for name in ("robot.png", "robot-preview.png", "street.png", "street-preview.png", "cutout.png")
    ]
    unrelated_visual = assets_dir / "user-image.png"
    for path in [*owned, unrelated, partial_shot, *generated_visuals, unrelated_visual]:
        path.write_bytes(b"test")
    monkeypatch.setattr(full_episode, "get_settings", lambda: SimpleNamespace(media_dir=tmp_path))

    async def plan_episode(_self, _episode):
        return plan

    async def generate_assets(_request):
        return _assets()

    async def produce_audio(*_args, **_kwargs):
        return {
            "audio_url": "/media/audio/mix-owned.mp3",
            "generated_audio_urls": [
                "/media/audio/voice-owned.mp3",
                "/media/audio/sfx-owned.mp3",
                "/media/audio/mix-owned.mp3",
            ],
            "character_lip_sync_cues": {},
        }

    def render_shots(_request):
        return SimpleNamespace(
            rendered_count=0,
            rendered_shots=[SimpleNamespace(video_url="/media/renders/shot-partial.mp4")],
            failures=["shot-1 failed"],
        )

    monkeypatch.setattr(full_episode.EpisodeProductionAgent, "plan", plan_episode)
    monkeypatch.setattr(full_episode, "inspect_episode_plan_integrity", lambda _plan: {"passed": True, "issues": []})
    monkeypatch.setattr(full_episode, "inspect_episode_audio_preflight", lambda *_args: {"passed": True, "issues": []})
    monkeypatch.setattr(full_episode, "inspect_episode_speech_continuity", lambda *_args: {"passed": True, "issues": []})
    monkeypatch.setattr(full_episode, "generate_episode_asset_pack", generate_assets)
    monkeypatch.setattr(full_episode, "remove_image_background", lambda _name: {"file_url": "/media/assets/cutout.png"})
    monkeypatch.setattr(full_episode, "inspect_episode_visual_assets", lambda *_args: {"passed": True, "failures": []})
    monkeypatch.setattr(full_episode, "inspect_shot_composition", lambda *_args: {"passed": True, "failures": []})
    monkeypatch.setattr(full_episode, "produce_episode_audio_with_lipsync", produce_audio)
    monkeypatch.setattr(full_episode, "render_episode_shots", render_shots)

    with pytest.raises(RuntimeError, match="One or more shots could not be rendered"):
        asyncio.run(full_episode.produce_episode(_request()))

    assert all(not path.exists() for path in owned)
    assert not partial_shot.exists()
    assert all(not path.exists() for path in generated_visuals)
    assert unrelated.exists()
    assert unrelated_visual.exists()


def test_full_episode_cleans_generated_visual_assets_when_visual_qc_fails(monkeypatch, tmp_path):
    assets_dir = tmp_path / "assets"
    assets_dir.mkdir()
    generated_paths = [assets_dir / name for name in
        ("robot.png", "robot-preview.png", "robot-cutout.png", "robot-cutout-preview.png")]
    unrelated = assets_dir / "user-image.png"
    for path in [*generated_paths, unrelated]:
        path.write_bytes(b"image")
    async def plan_episode(_self, _episode):
        return _plan()
    async def generate_assets(_request):
        return _assets()
    monkeypatch.setattr(full_episode, "get_settings", lambda: SimpleNamespace(media_dir=tmp_path))
    monkeypatch.setattr(full_episode.EpisodeProductionAgent, "plan", plan_episode)
    monkeypatch.setattr(full_episode, "generate_episode_asset_pack", generate_assets)
    monkeypatch.setattr(full_episode, "remove_image_background", lambda _name: {
        "file_url": "/media/assets/robot-cutout.png",
        "preview_url": "/media/assets/robot-cutout-preview.png",
    })
    monkeypatch.setattr(full_episode, "inspect_episode_visual_assets",
        lambda *_args: {"passed": False, "failures": ["invalid cutout"]})
    with pytest.raises(RuntimeError, match="Pre-render visual asset QC failed"):
        asyncio.run(full_episode.produce_episode(_request()))
    assert all(not path.exists() for path in generated_paths)
    assert unrelated.exists()


def test_full_episode_cleans_partial_generated_assets_when_generation_reports_failure(monkeypatch, tmp_path):
    assets_dir = tmp_path / "assets"
    assets_dir.mkdir()
    owned, preview, unrelated = (assets_dir / name for name in ("robot.png", "robot-preview.png", "keep.png"))
    for path in (owned, preview, unrelated):
        path.write_bytes(b"image")
    async def plan_episode(_self, _episode):
        return _plan()
    async def generate_assets(_request):
        result = _assets()
        result.failures = ["location-street: generation failed"]
        return result
    monkeypatch.setattr(full_episode, "get_settings", lambda: SimpleNamespace(media_dir=tmp_path))
    monkeypatch.setattr(full_episode.EpisodeProductionAgent, "plan", plan_episode)
    monkeypatch.setattr(full_episode, "generate_episode_asset_pack", generate_assets)
    with pytest.raises(RuntimeError, match="Visual asset generation was incomplete"):
        asyncio.run(full_episode.produce_episode(_request()))
    assert not owned.exists()
    assert not preview.exists()
    assert unrelated.exists()

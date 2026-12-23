import asyncio

from app.models.production import EpisodePlan
from app.services import episode_audio, lip_sync, sound_effects, speech, viseme_assets


def _plan():
    return EpisodePlan(
        title="Lip sync test",
        target_duration_seconds=30,
        visual_style="2D cartoon",
        characters=[
            {"id": "lina", "name": "Lina", "appearance_prompt": "A cartoon girl in a red coat."}
        ],
        shots=[{
            "id": "shot-1",
            "location": "Room",
            "visual_prompt": "Lina speaks in a room.",
            "character_ids": ["lina"],
            "duration_hint_seconds": 20,
            "narration": "This is the opening narration.",
            "narration_start_hint_seconds": 1,
            "dialogue": [{
                "character_id": "lina",
                "text": "Hello there!",
                "start_hint_seconds": 2,
                "allow_same_speaker_overlap": True,
            }],
        }],
    )


def test_audio_pipeline_returns_aligned_cues_and_mixes_sfx(monkeypatch):
    monkeypatch.setattr(
        viseme_assets,
        "generate_viseme_assets",
        lambda request: {
            "assets": [{"viseme": name, "image_name": f"lina-mouth-{name}.png"}
                       for name in ("rest", "open", "wide", "round", "closed", "teeth")]
        },
    )

    async def aligned(request):
        return {
            "audio_url": "/media/audio/lina-line.mp3",
            "aligned_text": "Hello there!",
            "cues": [{
                "kind": "mouth",
                "image_name": "lina-mouth-open.png",
                "start_time": request.start_offset_seconds + 0.1,
                "end_time": request.start_offset_seconds + 0.3,
                "x": request.x,
                "y": request.y,
                "z_index": request.z_index,
            }],
        }

    async def narrator_aligned(*args, **kwargs):
        return type("PathResult", (), {"name": "narrator.mp3"})(), {"aligned_text": "This is the opening narration."}

    async def sfx(*args, **kwargs):
        return []

    captured = {}

    def mix(request):
        captured["request"] = request
        return {"audio_url": "/media/audio/mixed.mp3", "duration_seconds": 30}

    monkeypatch.setattr(lip_sync, "synthesize_aligned_visemes", aligned)
    monkeypatch.setattr(speech, "synthesize_with_elevenlabs_alignment", narrator_aligned)
    monkeypatch.setattr(sound_effects, "generate_episode_sound_effects", sfx)
    def inspect_speech(tracks, **kwargs):
        captured["speech_tracks"] = tracks
        return {"passed": True, "speech_track_count": len(tracks), "issues": []}

    monkeypatch.setattr(episode_audio, "inspect_post_synthesis_speech", inspect_speech)
    monkeypatch.setattr(episode_audio, "inspect_audio_track_balance", lambda tracks: {"passed": True, "available": True, "issues": []})
    monkeypatch.setattr(episode_audio, "inspect_mixed_audio", lambda *args, **kwargs: {"passed": True, "available": True, "issues": []})
    monkeypatch.setattr(episode_audio, "mix_episode_audio", mix)

    result = asyncio.run(episode_audio.produce_episode_audio_with_lipsync(
        _plan(),
        {"lina": "voice-lina"},
        narrator_voice_id="voice-narrator",
    ))

    # The 20-second authored shot is expanded to the 30-second episode timeline (1.5x).
    assert result["audio_url"] == "/media/audio/mixed.mp3"
    assert result["character_lip_sync_cues"]["lina"][0]["start_time"] == 3.1
    assert result["voice_track_count"] == 2
    assert result["sound_effect_count"] == 0
    tracks = captured["request"].tracks
    assert tracks[0].track_type == "narration"
    assert tracks[0].start_seconds == 1.5
    assert tracks[1].track_type == "dialogue"
    assert tracks[1].start_seconds == 3.0
    assert result["post_synthesis_speech_check"]["passed"] is True
    assert captured["speech_tracks"][1]["allow_same_speaker_overlap"] is True
    assert captured["speech_tracks"][0]["expected_text"] == "This is the opening narration."
    assert captured["speech_tracks"][0]["aligned_text"] == "This is the opening narration."
    assert captured["speech_tracks"][1]["expected_text"] == "Hello there!"
    assert captured["speech_tracks"][1]["aligned_text"] == "Hello there!"



def test_standard_audio_pipeline_includes_post_synthesis_speech_qc(monkeypatch):
    async def synthesize(plan, assignments, **kwargs):
        return [{
            "audio_url": "/media/audio/lina.mp3",
            "track_type": "character_dialogue",
            "character_id": "lina",
            "shot_id": "shot-1",
            "shot_index": 0,
            "start_hint_seconds": 3.0,
            "allow_same_speaker_overlap": True,
            "text": "Hello there!",
            "provider_alignment": {"character_count": 11, "duration_seconds": 1.4, "aligned_text": "Hello there!"},
        }]

    async def sfx(*args, **kwargs):
        return []

    captured = {}

    def inspect_speech(tracks, **kwargs):
        captured["tracks"] = tracks
        return {"passed": True, "speech_track_count": len(tracks), "issues": []}

    monkeypatch.setattr(episode_audio, "synthesize_episode_dialogue", synthesize)
    monkeypatch.setattr(episode_audio, "generate_episode_sound_effects", sfx)
    monkeypatch.setattr(episode_audio, "inspect_post_synthesis_speech", inspect_speech)
    monkeypatch.setattr(
        episode_audio, "mix_episode_audio",
        lambda request: {"audio_url": "/media/audio/mixed.mp3", "duration_seconds": 30},
    )
    monkeypatch.setattr(episode_audio, "inspect_audio_track_balance", lambda tracks: {"passed": True, "available": True, "issues": []})
    monkeypatch.setattr(episode_audio, "inspect_mixed_audio", lambda *args, **kwargs: {"passed": True, "available": True, "issues": []})

    result = asyncio.run(episode_audio.produce_episode_audio(
        _plan(), {"lina": "voice-lina"}, narrator_voice_id="voice-narrator"
    ))

    assert result["post_synthesis_speech_check"]["passed"] is True
    assert captured["tracks"][0]["start_seconds"] == 3.0
    assert captured["tracks"][0]["shot_end_seconds"] == 30.0
    assert captured["tracks"][0]["allow_same_speaker_overlap"] is True
    assert captured["tracks"][0]["expected_text"] == "Hello there!"
    assert captured["tracks"][0]["aligned_text"] == "Hello there!"
    assert result["provider_alignment"] == [{
        "order": 0,
        "track_type": "character_dialogue",
        "character_id": "lina",
        "character_count": 11,
        "duration_seconds": 1.4,
        "aligned_text": "Hello there!",
    }]


def test_standard_audio_pipeline_cleans_voice_assets_when_sfx_generation_fails(monkeypatch, tmp_path):
    from types import SimpleNamespace
    import pytest

    audio_dir = tmp_path / "audio"
    audio_dir.mkdir()
    generated = audio_dir / "voice.mp3"
    generated.write_bytes(b"voice")
    preserved = audio_dir / "user-track.mp3"
    preserved.write_bytes(b"keep")

    async def synthesize(plan, assignments, **kwargs):
        return [{
            "audio_url": "/media/audio/voice.mp3",
            "track_type": "character_dialogue",
            "character_id": "lina",
            "shot_id": "shot-1",
            "shot_index": 0,
            "start_hint_seconds": 3.0,
            "text": "Hello there!",
            "provider_alignment": {"aligned_text": "Hello there!"},
        }]

    async def fail_sfx(*args, **kwargs):
        raise RuntimeError("sfx generation failed")

    monkeypatch.setattr(episode_audio, "get_settings", lambda: SimpleNamespace(media_dir=tmp_path))
    monkeypatch.setattr(episode_audio, "synthesize_episode_dialogue", synthesize)
    monkeypatch.setattr(episode_audio, "generate_episode_sound_effects", fail_sfx)
    monkeypatch.setattr(episode_audio, "inspect_post_synthesis_speech", lambda *args, **kwargs: {"passed": True})

    with pytest.raises(RuntimeError, match="sfx generation failed"):
        asyncio.run(episode_audio.produce_episode_audio(
            _plan(), {"lina": "voice-lina"}, narrator_voice_id="voice-narrator"
        ))

    assert not generated.exists()
    assert preserved.read_bytes() == b"keep"


def test_lipsync_pipeline_cleans_voice_assets_when_sfx_generation_fails(monkeypatch, tmp_path):
    from types import SimpleNamespace
    import pytest

    audio_dir = tmp_path / "audio"
    audio_dir.mkdir()
    preserved = audio_dir / "user-track.mp3"
    preserved.write_bytes(b"keep")

    monkeypatch.setattr(
        viseme_assets,
        "generate_viseme_assets",
        lambda request: {
            "assets": [
                {"viseme": name, "image_name": f"lina-mouth-{name}.png"}
                for name in ("rest", "open", "wide", "round", "closed", "teeth")
            ]
        },
    )

    async def narrator_aligned(*args, **kwargs):
        path = audio_dir / "narrator.mp3"
        path.write_bytes(b"narration")
        return path, {"aligned_text": "This is the opening narration."}

    async def aligned(request):
        path = audio_dir / "dialogue.mp3"
        path.write_bytes(b"dialogue")
        return {
            "audio_url": f"/media/audio/{path.name}",
            "aligned_text": "Hello there!",
            "cues": [],
        }

    async def fail_sfx(*args, **kwargs):
        raise RuntimeError("lipsync sfx generation failed")

    monkeypatch.setattr(episode_audio, "get_settings", lambda: SimpleNamespace(media_dir=tmp_path))
    monkeypatch.setattr(
        episode_audio,
        "inspect_post_synthesis_speech",
        lambda *args, **kwargs: {"passed": True, "speech_track_count": 2, "issues": []},
    )
    monkeypatch.setattr(
        episode_audio,
        "inspect_audio_track_balance",
        lambda *args, **kwargs: {"passed": True, "available": True, "issues": []},
    )
    monkeypatch.setattr(speech, "synthesize_with_elevenlabs_alignment", narrator_aligned)
    monkeypatch.setattr(lip_sync, "synthesize_aligned_visemes", aligned)
    monkeypatch.setattr(episode_audio, "generate_episode_sound_effects", fail_sfx)

    with pytest.raises(RuntimeError, match="lipsync sfx generation failed"):
        asyncio.run(episode_audio.produce_episode_audio_with_lipsync(
            _plan(), {"lina": "voice-lina"}, narrator_voice_id="voice-narrator"
        ))

    assert not (audio_dir / "narrator.mp3").exists()
    assert not (audio_dir / "dialogue.mp3").exists()
    assert preserved.read_bytes() == b"keep"


def test_sound_effect_batch_cleans_completed_assets_when_cancelled(monkeypatch, tmp_path):
    from pathlib import Path
    from types import SimpleNamespace
    import pytest

    audio_dir = tmp_path / "audio"
    audio_dir.mkdir()
    preserved = audio_dir / "user-track.mp3"
    preserved.write_bytes(b"keep")
    first_done = asyncio.Event()
    second_started = asyncio.Event()

    async def generate(description, **kwargs):
        if description == "First effect":
            path = audio_dir / "generated-sfx.mp3"
            path.write_bytes(b"generated")
            first_done.set()
            return path
        second_started.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(sound_effects, "get_settings", lambda: SimpleNamespace(media_dir=tmp_path))
    monkeypatch.setattr(sound_effects, "generate_sound_effect", generate)

    plan = _plan()
    shot = plan.shots[0].model_copy(update={
        "audio_cues": [
            {"kind": "sfx", "description": "First effect"},
            {"kind": "sfx", "description": "Second effect"},
        ]
    })
    plan = plan.model_copy(update={"shots": [shot]})

    async def scenario():
        task = asyncio.create_task(sound_effects.generate_episode_sound_effects(plan))
        await asyncio.wait_for(first_done.wait(), timeout=1)
        await asyncio.wait_for(second_started.wait(), timeout=1)
        # Let the first worker return and register its owned path before cancellation.
        await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(scenario())

    assert not (audio_dir / "generated-sfx.mp3").exists()
    assert preserved.read_bytes() == b"keep"

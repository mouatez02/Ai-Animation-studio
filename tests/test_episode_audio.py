import pytest

from app.models.production import EpisodePlan
from app.services import audio_mixer, episode_audio, lip_sync, sound_effects, speech, viseme_assets


def _plan():
    return EpisodePlan(
        title="Lip sync test",
        target_duration_seconds=20,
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
            "dialogue": [{
                "character_id": "lina",
                "text": "Hello there!",
                "start_hint_seconds": 2,
            }],
        }],
    )


@pytest.mark.asyncio
async def test_audio_pipeline_returns_aligned_cues_and_mixes_sfx(monkeypatch):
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

    async def narrator(*args, **kwargs):
        return type("PathResult", (), {"name": "narrator.mp3"})()

    async def sfx(*args, **kwargs):
        return []

    captured = {}

    def mix(request):
        captured["request"] = request
        return {"audio_url": "/media/audio/mixed.mp3", "duration_seconds": 20}

    monkeypatch.setattr(lip_sync, "synthesize_aligned_visemes", aligned)
    monkeypatch.setattr(speech, "synthesize_with_elevenlabs", narrator)
    monkeypatch.setattr(sound_effects, "generate_episode_sound_effects", sfx)
    monkeypatch.setattr(audio_mixer, "mix_episode_audio", mix)

    result = await episode_audio.produce_episode_audio_with_lipsync(
        _plan(),
        {"lina": "voice-lina"},
        narrator_voice_id="voice-narrator",
    )

    assert result["audio_url"] == "/media/audio/mixed.mp3"
    assert result["character_lip_sync_cues"]["lina"][0]["start_time"] == 2.1
    assert result["voice_track_count"] == 1
    assert captured["request"].tracks[0].track_type == "dialogue"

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
            "aligned_text": request.text,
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
        return {"path": type("PathResult", (), {"name": "narrator.mp3"})(),
                "aligned_text": args[0]}

    async def sfx(*args, **kwargs):
        return []

    captured = {}

    def mix(request):
        captured["request"] = request
        return {"audio_url": "/media/audio/mixed.mp3", "duration_seconds": 30}

    monkeypatch.setattr(lip_sync, "synthesize_aligned_visemes", aligned)
    monkeypatch.setattr(speech, "synthesize_with_elevenlabs_alignment", narrator)
    monkeypatch.setattr(sound_effects, "generate_episode_sound_effects", sfx)
    def inspect_speech(tracks, **kwargs):
        captured["speech_tracks"] = tracks
        return {"passed": True, "speech_track_count": len(tracks), "issues": []}

    monkeypatch.setattr(episode_audio, "inspect_post_synthesis_speech", inspect_speech)
    monkeypatch.setattr(episode_audio, "mix_episode_audio", mix)
    monkeypatch.setattr(episode_audio, "inspect_mixed_audio", lambda *_args, **_kwargs: {"passed": True, "warning_count": 0, "issues": []})
    monkeypatch.setattr(episode_audio, "inspect_audio_track_balance", lambda *_args, **_kwargs: {"passed": True, "warning_count": 0, "issues": []})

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
    assert result["post_mix_audio_check"]["passed"] is True
    assert result["pre_mix_track_balance_check"]["passed"] is True
    assert captured["speech_tracks"][1]["allow_same_speaker_overlap"] is True
    assert captured["speech_tracks"][1]["expected_text"] == "Hello there!"
    assert captured["speech_tracks"][1]["aligned_text"] == "Hello there!"
    assert captured["speech_tracks"][0]["expected_text"] == "This is the opening narration."
    assert captured["speech_tracks"][0]["aligned_text"] == "This is the opening narration."


def test_standard_audio_pipeline_runs_alignment_qc_for_narration_and_dialogue(monkeypatch):
    plan = _plan()
    tracks = [
        {"audio_url": "/media/audio/narrator.mp3", "track_type": "narration",
         "shot_id": "shot-1", "start_hint_seconds": 1.5,
         "shot_end_seconds": 30.0, "text": "This is the opening narration.",
         "aligned_text": "This is the opening narration."},
        {"audio_url": "/media/audio/lina.mp3", "track_type": "character_dialogue",
         "character_id": "lina", "shot_id": "shot-1", "start_hint_seconds": 3.0,
         "shot_end_seconds": 30.0, "text": "Hello there!",
         "aligned_text": "Hello there!", "allow_same_speaker_overlap": True},
    ]
    monkeypatch.setattr(episode_audio, "synthesize_episode_dialogue",
                        lambda *args, **kwargs: asyncio.sleep(0, result=tracks))
    async def no_sfx(*args, **kwargs):
        return []
    monkeypatch.setattr(sound_effects, "generate_episode_sound_effects", no_sfx)
    captured = {}
    def inspect(items, **kwargs):
        captured["tracks"] = items
        return {"passed": True, "alignment_check_count": 2, "issues": []}
    monkeypatch.setattr(episode_audio, "inspect_post_synthesis_speech", inspect)
    monkeypatch.setattr(episode_audio, "mix_episode_audio",
                        lambda request: {"audio_url": "/media/audio/mixed.mp3"})
    monkeypatch.setattr(episode_audio, "inspect_mixed_audio", lambda *_args, **_kwargs: {"passed": True, "warning_count": 0, "issues": []})
    monkeypatch.setattr(episode_audio, "inspect_audio_track_balance", lambda *_args, **_kwargs: {"passed": True, "warning_count": 0, "issues": []})
    result = asyncio.run(episode_audio.produce_episode_audio(
        plan, {"lina": "voice-lina"}, narrator_voice_id="voice-narrator"
    ))
    assert result["post_synthesis_speech_check"]["alignment_check_count"] == 2
    assert result["post_mix_audio_check"]["passed"] is True
    assert [item["track_type"] for item in captured["tracks"]] == ["narration", "dialogue"]
    assert captured["tracks"][0]["expected_text"] == "This is the opening narration."
    assert captured["tracks"][1]["aligned_text"] == "Hello there!"

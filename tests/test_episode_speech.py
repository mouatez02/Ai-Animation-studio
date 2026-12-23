import asyncio
import base64
from pathlib import Path
from types import SimpleNamespace

import httpx

import pytest

from app.models.production import EpisodePlan
from app.services import speech


def make_plan():
    return EpisodePlan(
        title="Voice Test",
        target_duration_seconds=30,
        visual_style="2D cartoon",
        characters=[
            {"id": "a", "name": "A", "appearance_prompt": "A round blue character."},
            {"id": "b", "name": "B", "appearance_prompt": "A tall orange character."},
        ],
        shots=[
            {
                "id": "shot-01",
                "visual_prompt": "Both characters meet in a room.",
                "duration_hint_seconds": 10,
                "dialogue": [
                    {"character_id": "a", "text": "Hello!", "start_hint_seconds": 1.2},
                    {"character_id": "b", "text": "Hi there!", "start_hint_seconds": 2.5},
                ],
            },
            {
                "id": "shot-02",
                "visual_prompt": "They walk outside together.",
                "duration_hint_seconds": 10,
                "dialogue": [
                    {"character_id": "a", "text": "Let's go.", "start_hint_seconds": 8},
                ],
            },
        ],
    )


def test_episode_dialogue_synthesis_preserves_order_voice_mapping_and_normalized_offsets(monkeypatch):
    calls = []

    async def fake_synthesize(text, *, voice_id, model_id, output_format):
        calls.append((text, voice_id))
        return Path(f"{text.replace(' ', '_')}.mp3")

    monkeypatch.setattr(speech, "synthesize_with_elevenlabs", fake_synthesize)
    result = asyncio.run(
        speech.synthesize_episode_dialogue(
            make_plan(),
            {"a": "voice-a", "b": "voice-b"},
        )
    )

    assert [item["text"] for item in result] == ["Hello!", "Hi there!", "Let's go."]
    assert [item["voice_id"] for item in result] == ["voice-a", "voice-b", "voice-a"]
    assert [item["order"] for item in result] == [0, 1, 2]
    assert result[0]["shot_id"] == "shot-01"
    # Both 10-second shots normalize to 15 seconds (1.5x local offsets).
    assert [item["start_hint_seconds"] for item in result] == [1.8, 3.75, 27.0]
    assert len(calls) == 3


def test_episode_dialogue_requires_voice_for_every_speaking_character():
    with pytest.raises(ValueError, match="Missing voice assignment"):
        asyncio.run(
            speech.synthesize_episode_dialogue(
                make_plan(),
                {"a": "voice-a"},
            )
        )


def test_episode_dialogue_rejects_unknown_character_voice_ids():
    with pytest.raises(ValueError, match="unknown character IDs"):
        asyncio.run(
            speech.synthesize_episode_dialogue(
                make_plan(),
                {"a": "voice-a", "b": "voice-b", "ghost": "voice-x"},
            )
        )


def test_episode_speech_uses_one_narrator_voice_and_character_voice_ids(monkeypatch):
    calls = []

    async def fake_synthesize(text, *, voice_id, model_id, output_format):
        calls.append((text, voice_id))
        return Path("generated.mp3")

    monkeypatch.setattr(speech, "synthesize_with_elevenlabs", fake_synthesize)
    plan = make_plan()
    plan.shots[0].narration = "One quiet morning, two friends met."
    plan.shots[0].narration_start_hint_seconds = 0.25

    result = asyncio.run(
        speech.synthesize_episode_dialogue(
            plan,
            {"a": "voice-a", "b": "voice-b"},
            narrator_voice_id="narrator-voice",
        )
    )

    assert result[0]["track_type"] == "narration"
    assert result[0]["voice_id"] == "narrator-voice"
    assert result[0]["start_hint_seconds"] == 0.375
    assert result[1]["track_type"] == "character_dialogue"
    assert result[1]["voice_id"] == "voice-a"
    assert calls[0] == ("One quiet morning, two friends met.", "narrator-voice")


def test_episode_narration_requires_a_narrator_voice(monkeypatch):
    plan = make_plan()
    plan.shots[0].narration = "The story begins."

    with pytest.raises(ValueError, match="narrator voice ID is required"):
        asyncio.run(speech.synthesize_episode_dialogue(plan, {"a": "voice-a", "b": "voice-b"}))



def test_episode_dialogue_preserves_intentional_overlap_metadata(monkeypatch):
    async def fake_synthesize(text, *, voice_id, model_id, output_format):
        return Path("generated.mp3")

    monkeypatch.setattr(speech, "synthesize_with_elevenlabs", fake_synthesize)
    plan = make_plan()
    plan.shots[0].dialogue[0].allow_same_speaker_overlap = True

    result = asyncio.run(
        speech.synthesize_episode_dialogue(
            plan, {"a": "voice-a", "b": "voice-b"}
        )
    )

    assert result[0]["allow_same_speaker_overlap"] is True
    assert result[1]["allow_same_speaker_overlap"] is False



def test_episode_dialogue_can_request_provider_alignment_without_changing_voice_mapping(monkeypatch):
    calls = []

    async def fake_aligned(text, *, voice_id, model_id, output_format):
        calls.append((text, voice_id, model_id, output_format))
        return Path("aligned.mp3"), {"character_count": len(text), "duration_seconds": 1.25, "aligned_text": text}

    monkeypatch.setattr(speech, "synthesize_with_elevenlabs_alignment", fake_aligned)
    result = asyncio.run(
        speech.synthesize_episode_dialogue(
            make_plan(),
            {"a": "voice-a", "b": "voice-b"},
            include_alignment=True,
        )
    )

    assert [call[1] for call in calls] == ["voice-a", "voice-b", "voice-a"]
    assert [item["provider_alignment"]["character_count"] for item in result] == [6, 9, 9]
    assert [item["provider_alignment"]["aligned_text"] for item in result] == ["Hello!", "Hi there!", "Let's go."]
    assert all(item["audio_url"] == "/media/audio/aligned.mp3" for item in result)


def test_elevenlabs_alignment_adapter_decodes_audio_and_preserves_request_options(
    monkeypatch, tmp_path
):
    audio_bytes = b"fake-mp3-audio"
    payload = {
        "audio_base64": base64.b64encode(audio_bytes).decode("ascii"),
        "normalized_alignment": {
            "characters": ["H", "i"],
            "character_start_times_seconds": [0.0, 0.18],
            "character_end_times_seconds": [0.16, 0.32],
        },
    }
    captured = {}

    class FakeClient:
        def __init__(self, timeout):
            captured["timeout"] = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, **kwargs):
            captured["url"] = url
            captured.update(kwargs)
            return httpx.Response(200, json=payload)

    monkeypatch.setattr(
        speech,
        "get_settings",
        lambda: SimpleNamespace(elevenlabs_api_key="test-key", media_dir=tmp_path),
    )
    monkeypatch.setattr(speech.httpx, "AsyncClient", FakeClient)

    path, alignment = asyncio.run(
        speech.synthesize_with_elevenlabs_alignment(
            "Hi",
            voice_id="stable-voice",
            model_id="eleven_multilingual_v2",
            output_format="mp3_44100_128",
        )
    )

    assert path.read_bytes() == audio_bytes
    assert alignment == {"character_count": 2, "duration_seconds": 0.32, "aligned_text": "Hi"}
    assert captured["url"].endswith("/v1/text-to-speech/stable-voice/with-timestamps")
    assert captured["params"] == {"output_format": "mp3_44100_128"}
    assert captured["json"] == {"text": "Hi", "model_id": "eleven_multilingual_v2"}
    assert captured["headers"]["xi-api-key"] == "test-key"


@pytest.mark.parametrize(
    "alignment",
    [
        {
            "characters": [],
            "character_start_times_seconds": [],
            "character_end_times_seconds": [],
        },
        {
            "characters": ["H", "i"],
            "character_start_times_seconds": [0.0],
            "character_end_times_seconds": [0.1, 0.2],
        },
        {
            "characters": ["H"],
            "character_start_times_seconds": ["nan"],
            "character_end_times_seconds": [0.2],
        },
        {
            "characters": ["H"],
            "character_start_times_seconds": [0.3],
            "character_end_times_seconds": [0.2],
        },
        {
            "characters": [""],
            "character_start_times_seconds": [0.0],
            "character_end_times_seconds": [0.1],
        },
    ],
)
def test_elevenlabs_alignment_adapter_rejects_invalid_provider_alignment(
    monkeypatch, tmp_path, alignment
):
    payload = {
        "audio_base64": base64.b64encode(b"audio").decode("ascii"),
        "alignment": alignment,
    }

    class FakeClient:
        def __init__(self, timeout):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, **kwargs):
            return httpx.Response(200, json=payload)

    monkeypatch.setattr(speech, "get_settings", lambda: SimpleNamespace(
        elevenlabs_api_key="test-key", media_dir=tmp_path
    ))
    monkeypatch.setattr(speech.httpx, "AsyncClient", FakeClient)

    with pytest.raises(RuntimeError, match="alignment"):
        asyncio.run(
            speech.synthesize_with_elevenlabs_alignment("Hi", voice_id="voice")
        )


@pytest.mark.parametrize("payload", [[], "unexpected", None, {"audio_base64": "YXVkaW8=", "alignment": []}])
def test_elevenlabs_alignment_adapter_rejects_non_object_response_shapes(
    monkeypatch, tmp_path, payload
):
    class FakeClient:
        def __init__(self, timeout):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, **kwargs):
            return httpx.Response(200, json=payload)

    monkeypatch.setattr(
        speech, "get_settings",
        lambda: SimpleNamespace(elevenlabs_api_key="test-key", media_dir=tmp_path),
    )
    monkeypatch.setattr(speech.httpx, "AsyncClient", FakeClient)

    with pytest.raises(RuntimeError, match="valid audio and character alignment"):
        asyncio.run(
            speech.synthesize_with_elevenlabs_alignment("Hi", voice_id="voice")
        )


def test_episode_dialogue_cleans_successful_parallel_outputs_when_one_task_fails(monkeypatch, tmp_path):
    audio_dir = tmp_path / "audio"
    audio_dir.mkdir()
    preserved = audio_dir / "existing.mp3"
    preserved.write_bytes(b"keep")

    async def fake_synthesize(text, *, voice_id, model_id, output_format):
        if text == "Hi there!":
            raise RuntimeError("provider failed")
        path = audio_dir / f"{text.replace(' ', '_').replace('!', '')}.mp3"
        path.write_bytes(b"generated")
        return path

    monkeypatch.setattr(speech, "get_settings", lambda: SimpleNamespace(media_dir=tmp_path))
    monkeypatch.setattr(speech, "synthesize_with_elevenlabs", fake_synthesize)

    with pytest.raises(RuntimeError, match="provider failed"):
        asyncio.run(speech.synthesize_episode_dialogue(make_plan(), {"a": "voice-a", "b": "voice-b"}))

    assert sorted(path.name for path in audio_dir.iterdir()) == ["existing.mp3"]
    assert preserved.read_bytes() == b"keep"



def test_episode_dialogue_cancellation_cleans_completed_outputs_and_preserves_user_audio(
    monkeypatch, tmp_path
):
    audio_dir = tmp_path / "audio"
    audio_dir.mkdir()
    preserved = audio_dir / "existing.mp3"
    preserved.write_bytes(b"keep")
    generated = audio_dir / "completed-line.mp3"
    completed = asyncio.Event()
    never_finish = asyncio.Event()

    async def fake_synthesize(text, *, voice_id, model_id, output_format):
        if text == "Hello!":
            generated.write_bytes(b"generated")
            completed.set()
            return generated
        await never_finish.wait()
        raise AssertionError("cancelled synthesis must not complete")

    monkeypatch.setattr(speech, "get_settings", lambda: SimpleNamespace(media_dir=tmp_path))
    monkeypatch.setattr(speech, "synthesize_with_elevenlabs", fake_synthesize)

    async def run_and_cancel():
        task = asyncio.create_task(
            speech.synthesize_episode_dialogue(
                make_plan(), {"a": "voice-a", "b": "voice-b"}
            )
        )
        await asyncio.wait_for(completed.wait(), timeout=1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(run_and_cancel())

    assert not generated.exists()
    assert preserved.read_bytes() == b"keep"
    assert sorted(path.name for path in audio_dir.iterdir()) == ["existing.mp3"]

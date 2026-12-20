import asyncio
from pathlib import Path

import pytest

from app.models.production import EpisodePlan
from app.services import speech


def make_plan():
    return EpisodePlan(
        title="Voice Test",
        target_duration_seconds=20,
        visual_style="2D cartoon",
        characters=[
            {"id": "a", "name": "A", "appearance_prompt": "A round blue character."},
            {"id": "b", "name": "B", "appearance_prompt": "A tall orange character."},
        ],
        shots=[
            {
                "id": "shot-01",
                "visual_prompt": "Both characters meet in a room.",
                "dialogue": [
                    {"character_id": "a", "text": "Hello!", "start_hint_seconds": 1.2},
                    {"character_id": "b", "text": "Hi there!", "start_hint_seconds": 2.5},
                ],
            },
            {
                "id": "shot-02",
                "visual_prompt": "They walk outside together.",
                "dialogue": [
                    {"character_id": "a", "text": "Let's go.", "start_hint_seconds": 8},
                ],
            },
        ],
    )


def test_episode_dialogue_synthesis_preserves_order_and_voice_mapping(monkeypatch):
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
    assert result[2]["start_hint_seconds"] == 8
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

import asyncio
from types import SimpleNamespace

import pytest
from pathlib import Path

from app.models.production import EpisodePlan
from app.services import sound_effects


def make_plan():
    return EpisodePlan(
        title="SFX Timeline",
        target_duration_seconds=15,
        visual_style="2D cartoon",
        characters=[{
            "id": "hero",
            "name": "Hero",
            "appearance_prompt": "A small green cartoon hero.",
        }],
        shots=[
            {
                "id": "shot-01",
                "visual_prompt": "The hero walks across a wooden room.",
                "duration_hint_seconds": 5,
                "audio_cues": [
                    {
                        "kind": "sfx",
                        "description": "Three footsteps on wooden floor.",
                        "start_hint_seconds": 1,
                        "duration_hint_seconds": 2,
                        "volume": 1.25,
                        "fade_in_seconds": 0.2,
                        "fade_out_seconds": 0.3,
                    }
                ],
            },
            {
                "id": "shot-02",
                "visual_prompt": "The hero opens a heavy door.",
                "duration_hint_seconds": 10,
                "audio_cues": [
                    {
                        "kind": "sfx",
                        "description": "A wooden door creaks open.",
                        "start_hint_seconds": 2,
                        "duration_hint_seconds": 3,
                    }
                ],
            },
        ],
    )


def test_episode_sfx_uses_absolute_timeline_and_shot_mapping(monkeypatch):
    calls = []

    async def fake_generate(description, *, duration_seconds, prompt_influence):
        calls.append((description, duration_seconds, prompt_influence))
        return Path("sfx-effect.mp3")

    monkeypatch.setattr(sound_effects, "generate_sound_effect", fake_generate)
    result = asyncio.run(
        sound_effects.generate_episode_sound_effects(
            make_plan(),
            prompt_influence=0.7,
        )
    )

    assert [item["shot_id"] for item in result] == ["shot-01", "shot-02"]
    assert [item["start_seconds"] for item in result] == [1, 7]
    assert [item["duration_seconds"] for item in result] == [2, 3]
    assert result[0]["volume"] == 1.25
    assert result[0]["fade_in_seconds"] == 0.2
    assert result[0]["fade_out_seconds"] == 0.3
    assert result[1]["volume"] == 0.8
    assert all(item["audio_url"].startswith("/media/audio/sfx-") for item in result)
    assert len(calls) == 2
    assert calls[0][2] == 0.7


def test_episode_sfx_respects_max_effect_count(monkeypatch):
    calls = []

    async def fake_generate(description, *, duration_seconds, prompt_influence):
        calls.append(description)
        return Path("effect.mp3")

    monkeypatch.setattr(sound_effects, "generate_sound_effect", fake_generate)
    result = asyncio.run(
        sound_effects.generate_episode_sound_effects(
            make_plan(),
            max_effects=1,
        )
    )
    assert len(result) == 1
    assert len(calls) == 1


def test_episode_without_sfx_returns_empty_list():
    plan = make_plan()
    for shot in plan.shots:
        shot.audio_cues = []
    assert asyncio.run(sound_effects.generate_episode_sound_effects(plan)) == []


def test_episode_sfx_scales_local_offsets_with_normalized_shot_duration(monkeypatch):
    plan = make_plan()
    plan.shots[0].duration_hint_seconds = 10
    plan.shots[1].duration_hint_seconds = 10
    plan.shots[0].audio_cues[0].start_hint_seconds = 4
    plan.shots[1].audio_cues[0].start_hint_seconds = 2

    async def fake_generate(description, *, duration_seconds, prompt_influence):
        return Path("sfx-effect.mp3")

    monkeypatch.setattr(sound_effects, "generate_sound_effect", fake_generate)
    result = asyncio.run(sound_effects.generate_episode_sound_effects(plan))

    # Each 10-second authored shot is normalized to 7.5 seconds.
    assert [item["start_seconds"] for item in result] == [3, 9]


def test_episode_sfx_scales_duration_and_fades_with_normalized_shot_duration(monkeypatch):
    plan = make_plan()
    plan.shots[0].duration_hint_seconds = 10
    plan.shots[1].duration_hint_seconds = 10

    async def fake_generate(description, *, duration_seconds, prompt_influence):
        return Path("sfx-effect.mp3")

    monkeypatch.setattr(sound_effects, "generate_sound_effect", fake_generate)
    result = asyncio.run(sound_effects.generate_episode_sound_effects(plan))

    # Both shots normalize from 10s to 7.5s, so all local cue timing scales by 0.75.
    assert result[0]["duration_seconds"] == 1.5
    assert result[0]["fade_in_seconds"] == 0.15
    assert result[0]["fade_out_seconds"] == 0.225
    assert result[1]["duration_seconds"] == 2.25


def test_episode_sfx_cleans_successful_parallel_outputs_when_one_task_fails(monkeypatch, tmp_path):
    audio_dir = tmp_path / "audio"
    audio_dir.mkdir()
    preserved = audio_dir / "user-music.mp3"
    preserved.write_bytes(b"keep")

    async def fake_generate(description, *, duration_seconds, prompt_influence):
        if "door" in description:
            raise RuntimeError("sfx provider failed")
        path = audio_dir / "generated-sfx.mp3"
        path.write_bytes(b"generated")
        return path

    monkeypatch.setattr(sound_effects, "get_settings", lambda: SimpleNamespace(media_dir=tmp_path))
    monkeypatch.setattr(sound_effects, "generate_sound_effect", fake_generate)

    with pytest.raises(RuntimeError, match="sfx provider failed"):
        asyncio.run(sound_effects.generate_episode_sound_effects(make_plan()))

    assert sorted(path.name for path in audio_dir.iterdir()) == ["user-music.mp3"]
    assert preserved.read_bytes() == b"keep"

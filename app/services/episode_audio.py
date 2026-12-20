"""One-call orchestration for narrator, character voices and SFX."""
from app.models.production import EpisodePlan
from app.models.speech import AudioMixRequest
from app.services.audio_mixer import mix_episode_audio
from app.services.sound_effects import generate_episode_sound_effects
from app.services.speech import synthesize_episode_dialogue


async def produce_episode_audio(
    plan: EpisodePlan,
    voice_assignments: dict[str, str],
    *,
    narrator_voice_id: str | None,
    max_effects: int = 60,
    prompt_influence: float = 0.5,
    normalize: bool = True,
) -> dict:
    voice_tracks = await synthesize_episode_dialogue(
        plan,
        voice_assignments,
        narrator_voice_id=narrator_voice_id,
    )
    sfx_tracks = await generate_episode_sound_effects(
        plan,
        max_effects=max_effects,
        prompt_influence=prompt_influence,
    )

    mix_tracks = []
    for item in voice_tracks:
        mix_tracks.append({
            "audio_url": item["audio_url"],
            "start_seconds": item["start_hint_seconds"],
            "volume": 1.0,
            "track_type": "narration" if item["track_type"] == "narration" else "dialogue",
        })
    for item in sfx_tracks:
        mix_tracks.append({
            "audio_url": item["audio_url"],
            "start_seconds": item["start_seconds"],
            "volume": 0.8,
            "track_type": "sfx",
        })

    if not mix_tracks:
        raise ValueError("The episode plan contains no voice or sound-effect tracks.")

    mixed = mix_episode_audio(AudioMixRequest(
        title=plan.title,
        duration_seconds=float(plan.target_duration_seconds),
        tracks=mix_tracks,
        normalize=normalize,
    ))
    return {
        "title": plan.title,
        **mixed,
        "voice_track_count": len(voice_tracks),
        "sound_effect_count": len(sfx_tracks),
        "track_count": len(mix_tracks),
    }

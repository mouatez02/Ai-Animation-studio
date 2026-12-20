"""One-call orchestration for narrator, character voices and SFX."""
from app.models.production import EpisodePlan, normalized_shot_durations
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
        duck_music_under_speech=duck_music_under_speech and background_music_url is not None,
    ))
    return {
        "title": plan.title,
        **mixed,
        "voice_track_count": len(voice_tracks),
        "sound_effect_count": len(sfx_tracks),
        "track_count": len(mix_tracks),
    }


async def produce_episode_audio_with_lipsync(
    plan: EpisodePlan,
    voice_assignments: dict[str, str],
    *,
    narrator_voice_id: str | None,
    mouth_positions: dict[str, dict] | None = None,
    max_effects: int = 60,
    prompt_influence: float = 0.5,
    normalize: bool = True,
    background_music_url: str | None = None,
    duck_music_under_speech: bool = True,
) -> dict:
    """Synthesize dialogue with aligned visemes and return cues on episode timeline."""
    from app.models.viseme_assets import VisemeAssetRequest
    from app.models.lip_sync import AlignedSpeechLipSyncRequest
    from app.services.viseme_assets import generate_viseme_assets
    from app.services.lip_sync import synthesize_aligned_visemes
    from app.services.speech import synthesize_with_elevenlabs

    character_ids = {character.id for character in plan.characters}
    unknown_ids = set(voice_assignments) - character_ids
    if unknown_ids:
        raise ValueError(f"Voice assignments contain unknown character IDs: {', '.join(sorted(unknown_ids))}")

    positions = mouth_positions or {}
    viseme_maps = {}
    for character in plan.characters:
        generated = generate_viseme_assets(VisemeAssetRequest(character_id=character.id))
        viseme_maps[character.id] = {item["viseme"]: item["image_name"] for item in generated["assets"]}

    voice_tracks = []
    cues_by_character: dict[str, list] = {}
    offset = 0.0
    durations = normalized_shot_durations(plan)
    for shot, duration in zip(plan.shots, durations):
        if shot.narration.strip():
            if not narrator_voice_id:
                raise ValueError("A narrator voice ID is required because the episode contains narration.")
            path = await synthesize_with_elevenlabs(shot.narration, voice_id=narrator_voice_id)
            voice_tracks.append({
                "audio_url": f"/media/audio/{path.name}",
                "start_seconds": round(offset + shot.narration_start_hint_seconds, 3),
                "track_type": "narration",
            })
        for line in shot.dialogue:
            voice_id = voice_assignments.get(line.character_id)
            if not voice_id:
                raise ValueError(f"Missing voice assignment for character '{line.character_id}'.")
            placement = positions.get(line.character_id, {})
            aligned = await synthesize_aligned_visemes(AlignedSpeechLipSyncRequest(
                text=line.text,
                voice_id=voice_id,
                viseme_images=viseme_maps[line.character_id],
                x=float(placement.get("x", 0)),
                y=float(placement.get("y", -100)),
                z_index=int(placement.get("z_index", 60)),
                start_offset_seconds=round(offset + line.start_hint_seconds, 3),
            ))
            voice_tracks.append({
                "audio_url": aligned["audio_url"],
                "start_seconds": round(offset + line.start_hint_seconds, 3),
                "track_type": "dialogue",
                "character_id": line.character_id,
            })
            cues_by_character.setdefault(line.character_id, []).extend(aligned["cues"])
        offset += duration

    sfx_tracks = await generate_episode_sound_effects(
        plan, max_effects=max_effects, prompt_influence=prompt_influence
    )
    mix_tracks = [
        {
            "audio_url": item["audio_url"],
            "start_seconds": item["start_seconds"],
            "volume": 1.0,
            "track_type": item["track_type"],
        }
        for item in voice_tracks
    ]
    mix_tracks.extend({
        "audio_url": item["audio_url"],
        "start_seconds": item["start_seconds"],
        "volume": 0.8,
        "track_type": "sfx",
    } for item in sfx_tracks)
    if background_music_url:
        mix_tracks.append({
            "audio_url": background_music_url,
            "start_seconds": 0,
            "volume": 0.65,
            "track_type": "music",
        })
    if not mix_tracks:
        raise ValueError("The episode plan contains no voice or sound-effect tracks.")

    mixed = mix_episode_audio(AudioMixRequest(
        title=plan.title,
        duration_seconds=float(plan.target_duration_seconds),
        tracks=mix_tracks,
        normalize=normalize,
        duck_music_under_speech=duck_music_under_speech and background_music_url is not None,
    ))
    return {
        "title": plan.title,
        **mixed,
        "voice_track_count": len(voice_tracks),
        "sound_effect_count": len(sfx_tracks),
        "track_count": len(mix_tracks),
        "character_lip_sync_cues": cues_by_character,
    }

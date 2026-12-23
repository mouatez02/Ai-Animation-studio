"""One-call orchestration for narrator, character voices and SFX."""
from pathlib import Path

from app.core.config import get_settings
from app.models.production import EpisodePlan, normalized_shot_durations
from app.models.speech import AudioMixRequest
from app.services.audio_mixer import mix_episode_audio
from app.services.media_storage import cleanup_generated_audio
from app.services.sound_effects import generate_episode_sound_effects
from app.services.speech import synthesize_episode_dialogue
from app.services.post_synthesis_speech_qc import inspect_post_synthesis_speech
from app.services.render_quality import inspect_mixed_audio, inspect_audio_track_balance


def _owned_audio_paths(items) -> list[Path]:
    """Extract only safe generated-audio URLs from this invocation's results."""
    paths = []
    for item in items:
        url = item.get("audio_url") if isinstance(item, dict) else None
        if not isinstance(url, str) or not url.startswith("/media/audio/"):
            continue
        filename = url.removeprefix("/media/audio/")
        if (
            not filename
            or filename in {".", ".."}
            or "/" in filename
            or "\\" in filename
            or Path(filename).name != filename
            or Path(filename).suffix.lower() != ".mp3"
        ):
            continue
        paths.append(Path(filename))
    return paths


def _cleanup_audio_results(*groups) -> None:
    paths = [path for group in groups for path in _owned_audio_paths(group)]
    cleanup_generated_audio(paths, get_settings().media_dir / "audio")


def _advisory_audio_qc(check, *args, **kwargs) -> dict:
    """Keep optional FFmpeg-based level checks from blocking audio production."""
    try:
        return check(*args, **kwargs)
    except RuntimeError as exc:
        message = str(exc)
        if "required for" not in message:
            raise
        return {
            "passed": None,
            "available": False,
            "warning_count": 0,
            "issues": [{
                "severity": "info",
                "code": "audio_qc_tool_unavailable",
                "message": message,
            }],
        }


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
        include_alignment=True,
    )
    sfx_tracks = []
    mixed = None
    try:
        speech_tracks = [
            {
                "audio_url": item["audio_url"],
                "start_seconds": item["start_hint_seconds"],
                "track_type": "narration" if item["track_type"] == "narration" else "dialogue",
                "character_id": item.get("character_id"),
                "shot_id": item["shot_id"],
                "shot_end_seconds": round(
                    sum(normalized_shot_durations(plan)[: item["shot_index"] + 1]), 3
                ),
                "allow_same_speaker_overlap": item.get("allow_same_speaker_overlap", False),
                "expected_text": item.get("text"),
                "aligned_text": (item.get("provider_alignment") or {}).get("aligned_text"),
            }
            for item in voice_tracks
        ]
        speech_continuity = inspect_post_synthesis_speech(
            speech_tracks, episode_duration=float(plan.target_duration_seconds)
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
                "volume": item.get("volume", 0.8),
                "fade_in_seconds": item.get("fade_in_seconds", 0),
                "fade_out_seconds": item.get("fade_out_seconds", 0),
                "track_type": "sfx",
            })

        if not mix_tracks:
            raise ValueError("The episode plan contains no voice or sound-effect tracks.")

        pre_mix_track_balance_check = _advisory_audio_qc(inspect_audio_track_balance, mix_tracks)
        mixed = mix_episode_audio(AudioMixRequest(
            title=plan.title,
            duration_seconds=float(plan.target_duration_seconds),
            tracks=mix_tracks,
            normalize=normalize,
        ))
        post_mix_audio_check = _advisory_audio_qc(
            inspect_mixed_audio,
            mixed["audio_url"],
            expected_duration_seconds=float(plan.target_duration_seconds),
        )
        return {
            "title": plan.title,
            **mixed,
            "pre_mix_track_balance_check": pre_mix_track_balance_check,
            "post_mix_audio_check": post_mix_audio_check,
            "voice_track_count": len(voice_tracks),
            "sound_effect_count": len(sfx_tracks),
            "track_count": len(mix_tracks),
            "post_synthesis_speech_check": speech_continuity,
            "provider_alignment": [
                {
                    "order": index,
                    "track_type": item["track_type"],
                    "character_id": item.get("character_id"),
                    **item["provider_alignment"],
                }
                for index, item in enumerate(voice_tracks)
                if item.get("provider_alignment") is not None
            ],
        }
    except BaseException:
        _cleanup_audio_results(
            voice_tracks,
            sfx_tracks,
            [mixed] if isinstance(mixed, dict) else [],
        )
        raise


async def produce_episode_audio_with_lipsync(
    plan: EpisodePlan,
    voice_assignments: dict[str, str],
    *,
    narrator_voice_id: str | None,
    mouth_positions: dict[str, dict] | None = None,
    max_effects: int = 60,
    prompt_influence: float = 0.5,
    normalize: bool = True,
) -> dict:
    """Synthesize dialogue with aligned visemes and place all cues on normalized episode time."""
    from app.models.viseme_assets import VisemeAssetRequest
    from app.models.lip_sync import AlignedSpeechLipSyncRequest
    from app.services.viseme_assets import generate_viseme_assets
    from app.services.lip_sync import synthesize_aligned_visemes
    from app.services.speech import synthesize_with_elevenlabs_alignment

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
    sfx_tracks = []
    mixed = None
    try:
        cues_by_character: dict[str, list] = {}
        offset = 0.0
        durations = normalized_shot_durations(plan)
        for shot, duration in zip(plan.shots, durations):
            scale = duration / shot.duration_hint_seconds
            if shot.narration.strip():
                if not narrator_voice_id:
                    raise ValueError("A narrator voice ID is required because the episode contains narration.")
                path, alignment = await synthesize_with_elevenlabs_alignment(
                    shot.narration, voice_id=narrator_voice_id
                )
                voice_tracks.append({
                    "audio_url": f"/media/audio/{path.name}",
                    "expected_text": shot.narration,
                    "aligned_text": alignment.get("aligned_text"),
                    "start_seconds": round(offset + shot.narration_start_hint_seconds * scale, 3),
                    "track_type": "narration",
                    "shot_id": shot.id,
                    "shot_end_seconds": round(offset + duration, 3),
                })
            for line in shot.dialogue:
                voice_id = voice_assignments.get(line.character_id)
                if not voice_id:
                    raise ValueError(f"Missing voice assignment for character '{line.character_id}'.")
                placement = positions.get(line.character_id, {})
                line_start = round(offset + line.start_hint_seconds * scale, 3)
                aligned = await synthesize_aligned_visemes(AlignedSpeechLipSyncRequest(
                    text=line.text,
                    voice_id=voice_id,
                    viseme_images=viseme_maps[line.character_id],
                    x=float(placement.get("x", 0)),
                    y=float(placement.get("y", -100)),
                    z_index=int(placement.get("z_index", 60)),
                    start_offset_seconds=line_start,
                ))
                voice_tracks.append({
                    "audio_url": aligned["audio_url"],
                    "start_seconds": line_start,
                    "track_type": "dialogue",
                    "character_id": line.character_id,
                    "shot_id": shot.id,
                    "shot_end_seconds": round(offset + duration, 3),
                    "allow_same_speaker_overlap": line.allow_same_speaker_overlap,
                    "expected_text": line.text,
                    "aligned_text": aligned.get("aligned_text"),
                })
                cues_by_character.setdefault(line.character_id, []).extend(aligned["cues"])
            offset += duration

        speech_continuity = inspect_post_synthesis_speech(
            voice_tracks, episode_duration=float(plan.target_duration_seconds)
        )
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
            "volume": item.get("volume", 0.8),
            "fade_in_seconds": item.get("fade_in_seconds", 0),
            "fade_out_seconds": item.get("fade_out_seconds", 0),
            "track_type": "sfx",
        } for item in sfx_tracks)
        if not mix_tracks:
            raise ValueError("The episode plan contains no voice or sound-effect tracks.")

        pre_mix_track_balance_check = _advisory_audio_qc(inspect_audio_track_balance, mix_tracks)
        mixed = mix_episode_audio(AudioMixRequest(
            title=plan.title,
            duration_seconds=float(plan.target_duration_seconds),
            tracks=mix_tracks,
            normalize=normalize,
        ))
        post_mix_audio_check = _advisory_audio_qc(
            inspect_mixed_audio,
            mixed["audio_url"],
            expected_duration_seconds=float(plan.target_duration_seconds),
        )
        return {
            "title": plan.title,
            **mixed,
            "pre_mix_track_balance_check": pre_mix_track_balance_check,
            "post_mix_audio_check": post_mix_audio_check,
            "voice_track_count": len(voice_tracks),
            "sound_effect_count": len(sfx_tracks),
            "track_count": len(mix_tracks),
            "character_lip_sync_cues": cues_by_character,
            "post_synthesis_speech_check": speech_continuity,
            # Internal ownership manifest for downstream full-episode rollback.
            "generated_audio_urls": [
                item["audio_url"] for item in [*voice_tracks, *sfx_tracks]
            ] + ([mixed["audio_url"]] if isinstance(mixed, dict) and mixed.get("audio_url") else []),
        }

    except BaseException:
        _cleanup_audio_results(
            voice_tracks,
            sfx_tracks,
            [mixed] if isinstance(mixed, dict) else [],
        )
        raise

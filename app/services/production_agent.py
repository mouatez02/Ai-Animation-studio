import json
import re
from typing import Any

import httpx
from pydantic import ValidationError

from app.core.config import get_settings
from app.models.production import EpisodePlan, EpisodeRequest


SYSTEM = """You are a senior animation showrunner, screenwriter and production director.
Create a complete, engaging episode plan from the user's brief. Make creative decisions autonomously.

OUTPUT CONTRACT
Return one valid JSON object and no Markdown. The object must contain:
title, logline, characters, shots, production_notes.
Each character: id, name, role, appearance_prompt, voice_profile, personality.
Each shot: id, location, visual_prompt, action, camera, character_ids, narration, narration_start_hint_seconds, dialogue, captions, audio_cues, duration_hint_seconds.
Each dialogue item: character_id, text, delivery, start_hint_seconds.
Each caption item: text, start_hint_seconds, end_hint_seconds.
Each audio cue: kind (exactly "sfx", "music", or "ambience"), description, start_hint_seconds, duration_hint_seconds.

STORY AND PACING
- Write a real beginning, escalating middle, climax and satisfying ending or deliberate next-episode hook.
- For a 60-second episode create about 8-12 distinct shots; scale shot count to duration (roughly one shot every 4-8 seconds).
- Allocate shot durations so their sum is close to the requested episode duration. Never make every shot the same duration by default.
- Every shot must advance the story or reveal character. Avoid repeating the same action or location description.
- Write concise narrator narration for each shot to connect the story. Keep the narrator off-screen and do not put narrator lines in character dialogue.
- Include dialogue in natural, speakable lines when the story benefits from it. Give each line to a character id that exists.
- Include meaningful facial expressions, gestures, body movement, reactions, staging and camera changes.
- Add concise captions only when useful; do not use captions as a substitute for dialogue.
- Include ambience and music continuity plus specific sound effects for important actions.
- Keep character appearance, costume, colors, props, geography and screen direction consistent.
- Give every character a distinctive reusable visual design and voice profile.
- Use the requested language for story text and dialogue.
- Do not claim images, voices or animation have already been generated. This is a production blueprint only.
- Keep every required field present and use the exact field names and value types in the output contract."""


def _first(mapping: dict[str, Any], *keys: str, default: Any = None) -> Any:
    for key in keys:
        value = mapping.get(key)
        if value is not None and value != "":
            return value
    return default


def _text(value: Any, default: str = "") -> str:
    if isinstance(value, str):
        return value.strip() or default
    if value is None:
        return default
    return str(value)


def normalize_plan(data: dict[str, Any], request: EpisodeRequest) -> dict[str, Any]:
    """Convert common LLM JSON variations into the strict internal production schema."""
    if not isinstance(data, dict):
        raise ValueError("The model response must be a JSON object.")

    characters = data.get("characters") or data.get("character_bible") or []
    normalized_characters: list[dict[str, Any]] = []
    for index, item in enumerate(characters if isinstance(characters, list) else []):
        if isinstance(item, str):
            item = {"name": item}
        if not isinstance(item, dict):
            continue
        cid = _text(_first(item, "id", "character_id", "slug"), f"character-{index + 1}")
        name = _text(_first(item, "name", "character_name"), f"Character {index + 1}")
        normalized_characters.append({
            "id": cid,
            "name": name,
            "role": _text(_first(item, "role", "story_role"), "Supporting character" if index else "Main character"),
            "appearance_prompt": _text(_first(item, "appearance_prompt", "visual_description", "appearance", "design"), f"Original 2D cartoon design for {name}; distinctive silhouette, face, costume and color palette."),
            "voice_profile": _text(_first(item, "voice_profile", "voice", "voice_description"), "Expressive, clearly distinguishable character voice."),
            "personality": _text(_first(item, "personality", "traits"), "Defined by the character's actions and dialogue."),
        })
    if not normalized_characters:
        normalized_characters = [{
            "id": "protagonist",
            "name": "Protagonist",
            "role": "Main character",
            "appearance_prompt": f"Original expressive 2D cartoon protagonist based on this story: {request.brief[:700]}",
            "voice_profile": "Clear, expressive lead voice.",
            "personality": "Curious, active and emotionally expressive.",
        }]
    valid_character_ids = {character["id"] for character in normalized_characters}
    default_character_id = normalized_characters[0]["id"]

    shots = data.get("shots") or data.get("scenes") or data.get("shot_list") or []
    normalized_shots: list[dict[str, Any]] = []
    for index, item in enumerate(shots if isinstance(shots, list) else []):
        if not isinstance(item, dict):
            continue
        shot_id = _text(_first(item, "id", "shot_id"), f"shot-{index + 1:02d}")
        visual = _text(_first(item, "visual_prompt", "visual_description", "visual", "description", "prompt"), request.brief)
        raw_dialogue = _first(item, "dialogue", "lines", "dialogue_lines", default=[])
        dialogue: list[dict[str, Any]] = []
        if isinstance(raw_dialogue, str):
            raw_dialogue = [{"text": raw_dialogue}]
        if isinstance(raw_dialogue, list):
            for line in raw_dialogue:
                if isinstance(line, str):
                    line = {"text": line}
                if not isinstance(line, dict):
                    continue
                line_text = _text(_first(line, "text", "line", "content", "dialogue"))
                if not line_text:
                    continue
                speaker = _text(_first(line, "character_id", "speaker_id", "speaker"), default_character_id)
                dialogue.append({
                    "character_id": speaker if speaker in valid_character_ids else default_character_id,
                    "text": line_text,
                    "delivery": _text(_first(line, "delivery", "emotion", "tone"), "natural"),
                    "start_hint_seconds": _first(line, "start_hint_seconds", "start_seconds", default=0),
                })

        raw_captions = _first(item, "captions", "subtitles", "on_screen_text", default=[])
        captions: list[dict[str, Any]] = []
        if isinstance(raw_captions, str):
            raw_captions = [raw_captions]
        if isinstance(raw_captions, list):
            for caption in raw_captions:
                if isinstance(caption, str):
                    caption = {"text": caption}
                if not isinstance(caption, dict):
                    continue
                caption_text = _text(_first(caption, "text", "content", "caption"))
                if caption_text:
                    start = _first(caption, "start_hint_seconds", "start_seconds", default=0)
                    end = _first(caption, "end_hint_seconds", "end_seconds", default=max(float(start) + 1, 1))
                    captions.append({"text": caption_text, "start_hint_seconds": start, "end_hint_seconds": end})

        raw_audio = _first(item, "audio_cues", "sound", "sound_design", "audio", default=[])
        audio_cues: list[dict[str, Any]] = []
        if isinstance(raw_audio, str):
            raw_audio = [raw_audio]
        if isinstance(raw_audio, list):
            for cue in raw_audio:
                if isinstance(cue, str):
                    cue = {"description": cue}
                if not isinstance(cue, dict):
                    continue
                description = _text(_first(cue, "description", "prompt", "text", "sound"))
                if not description:
                    continue
                raw_kind = _text(_first(cue, "kind", "type", "category"), "ambience").lower()
                if raw_kind in {"sfx", "effect", "sound_effect", "sound effect"}:
                    kind = "sfx"
                elif raw_kind in {"music", "score", "theme"}:
                    kind = "music"
                else:
                    kind = "ambience"
                audio_cues.append({
                    "kind": kind,
                    "description": description,
                    "start_hint_seconds": _first(cue, "start_hint_seconds", "start_seconds", default=0),
                    "duration_hint_seconds": _first(cue, "duration_hint_seconds", "duration_seconds", default=2),
                })

        raw_ids = _first(item, "character_ids", "characters", "cast", default=[default_character_id])
        if not isinstance(raw_ids, list):
            raw_ids = [raw_ids]
        character_ids = []
        for value in raw_ids:
            cid = _text(value.get("id") or value.get("character_id")) if isinstance(value, dict) else _text(value)
            if cid in valid_character_ids and cid not in character_ids:
                character_ids.append(cid)
        for line in dialogue:
            if line["character_id"] not in character_ids:
                character_ids.append(line["character_id"])

        duration = _first(item, "duration_hint_seconds", "duration_seconds", "duration", default=max(3, request.target_duration_seconds / max(len(shots), 1)))
        normalized_shots.append({
            "id": shot_id,
            "location": _text(_first(item, "location", "setting", "environment")),
            "visual_prompt": visual[:1800],
            "action": _text(_first(item, "action", "movement", "performance"), visual)[:1000],
            "camera": _text(_first(item, "camera", "camera_direction", "framing"), "Medium shot with motivated camera movement"),
            "character_ids": character_ids or [default_character_id],
            "narration": _text(_first(item, "narration", "voiceover", "voice_over", "narrator_text"))[:1600],
            "narration_start_hint_seconds": _first(item, "narration_start_hint_seconds", "voiceover_start_seconds", default=0),
            "dialogue": dialogue[:30],
            "captions": captions[:40],
            "audio_cues": audio_cues[:30],
            "duration_hint_seconds": min(60, max(0.1, float(duration))),
        })

    if not normalized_shots:
        normalized_shots = [{
            "id": "shot-01",
            "location": "Opening location",
            "visual_prompt": request.brief[:1800],
            "action": "Introduce the story and protagonist.",
            "camera": "Wide establishing shot followed by a gentle push-in.",
            "character_ids": [default_character_id],
            "narration": "A brief opening narration introduces the story and its setting.",
            "narration_start_hint_seconds": 0,
            "dialogue": [],
            "captions": [],
            "audio_cues": [{"kind": "ambience", "description": "Environmental ambience matching the opening location."}],
            "duration_hint_seconds": float(request.target_duration_seconds),
        }]

    # Normalize shot timing so the complete timeline covers the requested episode.
    # Preserve relative pacing while avoiding a plan that ends far too early or late.
    if normalized_shots:
        total = sum(shot["duration_hint_seconds"] for shot in normalized_shots)
        if total > 0:
            scale = request.target_duration_seconds / total
            for shot in normalized_shots:
                shot["duration_hint_seconds"] = round(
                    min(60, max(0.5, shot["duration_hint_seconds"] * scale)), 2
                )
        # Correct rounding drift on the final shot.
        current_total = sum(shot["duration_hint_seconds"] for shot in normalized_shots)
        drift = round(request.target_duration_seconds - current_total, 2)
        if abs(drift) > 0.001:
            normalized_shots[-1]["duration_hint_seconds"] = round(
                max(0.5, normalized_shots[-1]["duration_hint_seconds"] + drift), 2
            )

    notes = data.get("production_notes") or []
    if isinstance(notes, str):
        notes = [notes]
    production_notes = [_text(note) for note in notes if _text(note)] if isinstance(notes, list) else []
    production_notes.append(
        "Shot durations are normalized to the requested episode runtime; timing hints are planning estimates."
    )
    return {
        "title": _text(_first(data, "title", "episode_title"), "Untitled episode")[:160],
        "logline": _text(_first(data, "logline", "summary", "synopsis"), request.brief[:500])[:500],
        "target_duration_seconds": request.target_duration_seconds,
        "visual_style": request.visual_style,
        "characters": normalized_characters[:20],
        "shots": normalized_shots[:100],
        "production_notes": production_notes[:30],
    }


class EpisodeProductionAgent:
    async def plan(self, request: EpisodeRequest) -> EpisodePlan:
        cfg = get_settings()
        api_key = cfg.gemini_api_key or cfg.llm_api_key
        if not all((cfg.llm_base_url, api_key, cfg.llm_model)):
            return self.fallback(request)

        try:
            async with httpx.AsyncClient(timeout=cfg.llm_timeout_seconds) as client:
                response = await client.post(
                    cfg.llm_base_url.rstrip("/") + "/chat/completions",
                    headers={"Authorization": f"Bearer {api_key}"},
                    json={
                        "model": cfg.llm_model,
                        "response_format": {"type": "json_object"},
                        "messages": [
                            {"role": "system", "content": SYSTEM},
                            {"role": "user", "content": request.model_dump_json()},
                        ],
                    },
                )
                if response.is_error:
                    detail = response.text[:1200].replace(api_key, "[REDACTED]")
                    raise RuntimeError(f"Gemini API returned HTTP {response.status_code}: {detail}")
                payload = response.json()
                raw = payload["choices"][0]["message"]["content"]
                if isinstance(raw, list):
                    raw = "".join(part.get("text", "") for part in raw if isinstance(part, dict))
                raw = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", str(raw), flags=re.IGNORECASE)
                data = normalize_plan(json.loads(raw), request)
                return EpisodePlan.model_validate(data)
        except RuntimeError:
            raise
        except (httpx.HTTPError, KeyError, IndexError, json.JSONDecodeError, TypeError, ValueError, ValidationError) as exc:
            raise RuntimeError(f"Episode planning failed: {exc}") from exc

    @staticmethod
    def fallback(request: EpisodeRequest) -> EpisodePlan:
        return EpisodePlan(
            title="Untitled episode",
            logline="A minimal fallback blueprint generated because no LLM is configured.",
            target_duration_seconds=request.target_duration_seconds,
            visual_style=request.visual_style,
            characters=[{
                "id": "protagonist",
                "name": "Protagonist",
                "role": "Main character",
                "appearance_prompt": "A distinctive original cartoon protagonist; define consistent silhouette, face, outfit and palette from the story brief.",
                "voice_profile": "Clear, expressive lead voice matching the character's age and personality.",
                "personality": "To be inferred from the supplied story.",
            }],
            shots=[{
                "id": "shot-01",
                "location": "Opening location from the brief",
                "visual_prompt": request.brief[:1700],
                "action": "Establish the setting and introduce the protagonist.",
                "camera": "Wide establishing shot, then gentle push-in.",
                "character_ids": ["protagonist"],
                "narration": "A brief opening narration introduces the protagonist and the world of the story.",
                "narration_start_hint_seconds": 0,
                "dialogue": [],
                "captions": [],
                "audio_cues": [
                    {"kind": "ambience", "description": "Subtle environmental ambience matching the location."},
                    {"kind": "music", "description": "Original understated opening theme."},
                ],
                "duration_hint_seconds": min(8, request.target_duration_seconds),
            }],
            production_notes=[
                "This is a minimal fallback plan; configure an LLM provider for full story breakdown.",
                "Image, voice, animation and audio generation adapters are not connected in this milestone.",
            ],
        )

import json
import httpx
from app.core.config import get_settings
from app.models.production import EpisodePlan, EpisodeRequest

SYSTEM = """You are an autonomous animation episode director and production planner.
Turn the user's episode brief into a complete, executable production blueprint.
Return JSON only matching EpisodePlan: title, logline, target_duration_seconds, visual_style,
characters, shots, production_notes.
Create a character bible with stable IDs and detailed reusable appearance prompts and distinct voice profiles.
Break the episode into cinematic shots. Every shot must specify visual_prompt, action, camera,
character_ids, dialogue, captions, audio_cues and duration_hint_seconds.
Dialogue lines identify their speaker by character_id. Captions should be concise and readable.
Audio cues must include purposeful sound effects, ambience and music where appropriate.
Maintain continuity of character appearance, locations, props, screen direction and story logic.
Use the requested language. Make specific creative decisions instead of asking the user to choose assets.
Do not claim that media has already been generated; this is a production plan, not rendered output."""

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
                    # Preserve Google's diagnostic message so configuration/model errors
                    # are visible in the API response instead of only "404 Not Found".
                    detail = response.text[:1200].replace(api_key, "[REDACTED]")
                    raise RuntimeError(
                        f"Gemini API returned HTTP {response.status_code}: {detail}"
                    )
                raw = response.json()["choices"][0]["message"]["content"]
                data = json.loads(raw)
                data["target_duration_seconds"] = request.target_duration_seconds
                data["visual_style"] = request.visual_style

                # Normalize common LLM variations into the strict production schema.
                shots = data.get("shots", [])
                for index, shot in enumerate(shots):
                    if not isinstance(shot, dict):
                        continue
                    shot.setdefault("id", f"shot-{int(shot.get('shot_number', index + 1)):02d}")
                    shot.pop("shot_number", None)
                    if "visual_prompt" not in shot:
                        shot["visual_prompt"] = (
                            shot.pop("visual_description", None)
                            or shot.pop("visual", None)
                            or shot.pop("description", None)
                            or request.brief
                        )
                    if isinstance(shot.get("captions"), str):
                        shot["captions"] = [{"text": shot["captions"]}]
                    elif isinstance(shot.get("captions"), list):
                        shot["captions"] = [
                            {"text": item} if isinstance(item, str) else item
                            for item in shot["captions"]
                        ]
                    if isinstance(shot.get("audio_cues"), str):
                        shot["audio_cues"] = [{"kind": "ambience", "description": shot["audio_cues"]}]
                    elif isinstance(shot.get("audio_cues"), list):
                        normalized_audio = []
                        for cue in shot["audio_cues"]:
                            if isinstance(cue, str):
                                lower = cue.lower()
                                kind = "music" if "music" in lower or "score" in lower else ("sfx" if "sound effect" in lower or "sfx" in lower else "ambience")
                                normalized_audio.append({"kind": kind, "description": cue})
                            else:
                                normalized_audio.append(cue)
                        shot["audio_cues"] = normalized_audio
                    if isinstance(shot.get("dialogue"), str):
                        shot["dialogue"] = []
                    elif isinstance(shot.get("dialogue"), list):
                        shot["dialogue"] = [
                            {"character_id": item.get("character_id") or item.get("speaker_id") or (data.get("characters") or [{}])[0].get("id", "protagonist"),
                             "text": item} if isinstance(item, str) else item
                            for item in shot["dialogue"]
                        ]

                return EpisodePlan.model_validate(data)
        except (httpx.HTTPError, KeyError, IndexError, json.JSONDecodeError, ValueError) as exc:
            raise RuntimeError(f"Episode planning failed: {exc}") from exc

    @staticmethod
    def fallback(request: EpisodeRequest) -> EpisodePlan:
        return EpisodePlan(
            title="Untitled episode",
            logline="A first production blueprint generated from the episode brief.",
            target_duration_seconds=request.target_duration_seconds,
            visual_style=request.visual_style,
            characters=[{
                "id": "protagonist",
                "name": "Protagonist",
                "role": "Main character",
                "appearance_prompt": "A distinctive original cartoon protagonist; define consistent silhouette, face, outfit and palette from the story brief.",
                "voice_profile": "Clear, expressive lead voice matching the character's age and personality.",
                "personality": "To be inferred from the supplied story."
            }],
            shots=[{
                "id": "shot-01",
                "location": "Opening location from the brief",
                "visual_prompt": request.brief[:1700],
                "action": "Establish the setting and introduce the protagonist.",
                "camera": "Wide establishing shot, then gentle push-in.",
                "character_ids": ["protagonist"],
                "dialogue": [],
                "captions": [],
                "audio_cues": [
                    {"kind": "ambience", "description": "Subtle environmental ambience matching the location."},
                    {"kind": "music", "description": "Original understated opening theme."}
                ],
                "duration_hint_seconds": min(8, request.target_duration_seconds)
            }],
            production_notes=[
                "Configure an LLM provider for full script breakdown and shot-by-shot creative decisions.",
                "Image, voice, animation and audio generation adapters are not connected in this milestone."
            ]
        )

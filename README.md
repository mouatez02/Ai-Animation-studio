# AI Animation Agent

An agent-first system for turning an episode brief or script into a fully produced animated episode. The intended product is an autonomous creative production agent—not a manual animation editor.

## Product direction

The user provides a story, script or episode brief. The agent is responsible for story breakdown, character design, locations, shot composition, dialogue, voice casting, animation direction, sound, captions, continuity checks and final assembly.

## Current implementation status

- FastAPI service and configuration.
- LLM-backed episode planning endpoint: `POST /api/v1/episodes/plan`.
- Normalized shot, dialogue, subtitle and sound-design output; shot timing is scaled to the requested runtime.
- `POST /api/v1/episodes/assets` builds reusable character, location and shot asset prompts. This is planning, not image generation.
- `POST /api/v1/episodes/assets/upload` validates and normalizes PNG, JPEG and WEBP uploads into PNG assets.
- `POST /api/v1/episodes/speech` sends text to ElevenLabs and saves the returned MP3 under `media/audio`. Supply a stable ElevenLabs voice ID for each character. Default model is `eleven_multilingual_v2`; voice and language availability depend on the ElevenLabs account and selected voice.
- Configure `ELEVENLABS_API_KEY` in local `.env`. Never commit or share the key. The endpoint uses the key only on the server.
- `POST /api/v1/episodes/animate-still` creates camera motion from still images (`slow_zoom`, `pan_left`, `pan_right`, `ken_burns`).
- `POST /api/v1/episodes/animate-character` animates independently supplied transparent PNG layers using keyframes and `wave`, `walk`, `idle` presets.
- Character animation accepts timed transparent expression and mouth overlays through `face_cues`. Cues are manually authored; automatic phoneme extraction and audio-driven lip-sync are not yet implemented.
- Character/still render outputs are silent MP4 files. FFmpeg must be installed and available on PATH.
- `GET /api/v1/capabilities` reports configured provider integrations.

## Generate a voice line

Send `POST /api/v1/episodes/speech`:

```json
{
  "text": "Welcome to our new adventure!",
  "voice_id": "YOUR_ELEVENLABS_VOICE_ID",
  "model_id": "eleven_multilingual_v2",
  "output_format": "mp3_44100_128"
}
```

The response contains an `audio_url` such as `/media/audio/voice-....mp3`. The API key is read from server settings, never from the request body.

## Requirements and run

- Python 3.11+
- FFmpeg installed and available on PATH
- Copy `.env.example` to `.env`, then configure the LLM endpoint and key plus `ELEVENLABS_API_KEY`.

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
pip install -e .
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs. Never commit or share `.env`.

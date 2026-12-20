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
- `POST /api/v1/episodes/animate-still` creates camera motion from still images (`slow_zoom`, `pan_left`, `pan_right`, `ken_burns`).
- `POST /api/v1/episodes/animate-character` animates independently supplied transparent PNG layers using keyframes and `wave`, `walk`, `idle` presets.
- Character animation also accepts `face_cues`: timed transparent PNG overlays with `kind` set to `expression` or `mouth`, `start_time`, `end_time`, `x`, `y` and `z_index`. Supply separate artwork for expressions and mouth shapes (for example, rest, open, A, O). Cues on the same track cannot overlap. The renderer composites active overlays at their specified frame times.
- Face cues are manually authored timeline cues; automatic phoneme extraction, audio-driven lip-sync, face tracking and automatic facial rigging are not implemented.
- Character/still render outputs are silent MP4 files. FFmpeg must be installed and available on PATH.
- `GET /api/v1/capabilities` reports configured provider integrations.

## Facial overlay example

```json
{
  "duration_seconds": 3,
  "layers": [
    {"name": "body", "image_name": "character_body.png", "keyframes": [{"time": 0}]}
  ],
  "face_cues": [
    {"kind": "expression", "image_name": "happy_face.png", "start_time": 0, "end_time": 3, "x": 0, "y": -90, "z_index": 30},
    {"kind": "mouth", "image_name": "mouth_open.png", "start_time": 0.4, "end_time": 0.8, "x": 0, "y": -75, "z_index": 40},
    {"kind": "mouth", "image_name": "mouth_rest.png", "start_time": 0.8, "end_time": 3, "x": 0, "y": -75, "z_index": 40}
  ]
}
```

Overlay coordinates are relative to the 1280x720 frame center. All overlay PNGs must already exist in `media/assets`.

## Requirements and run

- Python 3.11+
- FFmpeg installed and available on PATH
- Copy `.env.example` to `.env`, then configure the LLM endpoint and key.

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
pip install -e .
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs. Never commit or share `.env`.

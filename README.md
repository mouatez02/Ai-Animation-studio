# AI Animation Studio

An agent-assisted 2D animation studio. This first milestone provides a FastAPI backend, a provider-neutral LLM adapter, validated scene specifications, and a Pillow/FFmpeg renderer.

## Features
- Natural-language animation requests.
- Optional OpenAI-compatible LLM planning, with deterministic fallback.
- Structured 2D cartoon scenes, captions and simple character animation.
- MP4 export through FFmpeg.
- Safe-by-default: model output is validated scene data; arbitrary generated Python is never executed.

## Requirements
- Python 3.11+
- FFmpeg on PATH for MP4 export
- Optional OpenAI-compatible API credentials

## Quick start

    python -m venv .venv
    # Windows: .venv\\Scripts\\activate
    # macOS/Linux: source .venv/bin/activate
    pip install -e .
    uvicorn app.main:app --reload

Open http://127.0.0.1:8000/docs. Copy .env.example to .env to configure an LLM. Never commit credentials.

See docs/ARCHITECTURE.md for design and roadmap.
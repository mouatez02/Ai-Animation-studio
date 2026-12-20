# AI Animation Studio

An agent-assisted 2D animation studio. The first milestone includes a FastAPI backend, optional LLM scene planning, a procedural 2D renderer and MP4 export.

## Features
- Natural-language animation requests and validated scene plans.
- OpenAI-compatible LLM endpoint, with a deterministic fallback when no API credentials are configured.
- Procedural cartoon characters, backgrounds and captions.
- Optional local text-to-speech narration using Piper.
- MP4 encoding and audio muxing through FFmpeg.
- Safe-by-default: model output is validated scene data; arbitrary generated Python is never executed.

## Requirements
- Python 3.11+
- FFmpeg installed and available on PATH
- Optional OpenAI-compatible API credentials
- Optional Piper executable and a compatible voice model for narration

## Quick start

    python -m venv .venv
    # Windows: .venv\\Scripts\\activate
    # macOS/Linux: source .venv/bin/activate
    pip install -e .
    uvicorn app.main:app --reload

Open http://127.0.0.1:8000/docs. Use POST `/api/v1/projects/render-demo` for a demo or POST `/api/v1/projects/render` with a prompt and duration.

## Optional AI planning

Copy `.env.example` to `.env`, then set `LLM_BASE_URL`, `LLM_API_KEY` and `LLM_MODEL`. The app uses an OpenAI-compatible `/chat/completions` endpoint. Keep secrets out of Git.

## Optional voice narration

Install Piper and download a compatible voice model separately. Set `PIPER_EXECUTABLE` and `PIPER_VOICE_MODEL` in `.env`. Add spoken text to each scene's `narration` field (the AI planner can generate this). Leave the model path empty to disable TTS. Voice generation is local; music and sound effects are planned for a later milestone.

See `docs/ARCHITECTURE.md` for the design and roadmap.

## Web workspace

The first React + TypeScript workspace is in `frontend/`.

Run the backend in one terminal:

    pip install -e .
    uvicorn app.main:app --reload

Run the frontend in a second terminal:

    cd frontend
    npm install
    npm run dev

Open http://localhost:5173. The frontend calls the API at http://127.0.0.1:8000 by default. To change it, create `frontend/.env` with `VITE_API_URL=http://your-backend-host:8000`.

The workspace currently includes the animation brief, duration selection, demo render, MP4 preview/download and agent activity panel. Project library, asset management and advanced settings are placeholders for upcoming milestones.

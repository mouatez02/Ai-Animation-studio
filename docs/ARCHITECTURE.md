# Architecture and roadmap

## Current milestone
- FastAPI API and Pydantic validation.
- OpenAI-compatible LLM adapter with deterministic fallback.
- Pillow procedural 2D cartoon renderer and FFmpeg MP4 encoding.
- LLM output is validated scene data; arbitrary generated Python is never executed.

## Security decision
Running arbitrary code inside the API process is unsafe. A future coding agent must use an isolated worker/container with filesystem and network restrictions, CPU and memory quotas, timeouts, and explicit approval policy.

## Roadmap
1. Reliable 2D scene generation and export (current).
2. React workspace, project persistence, job status and previews.
3. Tool-using coding agent with planning, file tools, tests and sandboxed terminal.
4. Character consistency, richer movement, voice-over, subtitles and sound.
5. Visual inspection and iterative repair.
6. Optional 3D rendering engine and desktop packaging.

## Configuration
Set LLM_BASE_URL, LLM_API_KEY and LLM_MODEL in a local .env file. The application appends /chat/completions to the base URL. Never commit credentials.
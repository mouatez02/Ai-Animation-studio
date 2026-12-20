# Architecture and roadmap

## Current milestone
- FastAPI API and Pydantic validation.
- OpenAI-compatible LLM adapter with deterministic fallback.
- Pillow procedural 2D cartoon renderer and FFmpeg MP4 encoding.
- Optional Piper local text-to-speech for scene narration, mixed into the exported MP4.
- LLM output is validated scene data; arbitrary generated Python is never executed.

## Audio design
Narration is stored per scene. When a Piper executable and voice model are configured, the renderer generates voice WAV files locally and aligns them to their scene start times before muxing audio into MP4. Without Piper configuration, the video is exported silently. Background music, sound effects, multiple character voices and lip synchronization are future milestones.

## Security decision
Running arbitrary code inside the API process is unsafe. A future coding agent must use an isolated worker/container with filesystem and network restrictions, CPU and memory quotas, timeouts, and explicit approval policy.

## Roadmap
1. Reliable 2D scene generation and export (current).
2. React workspace, project persistence, job status and previews.
3. Tool-using coding agent with planning, file tools, tests and sandboxed terminal.
4. Character consistency, richer movement, voice selection, music, sound effects and subtitles.
5. Visual inspection and iterative repair.
6. Optional 3D rendering engine and desktop packaging.

## Configuration
Set `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL` for AI planning. Set `PIPER_VOICE_MODEL` to a local Piper `.onnx` voice model to enable narration. Never commit credentials or downloaded model weights.

# AI Animation Agent

An agent-first system for turning an episode brief or script into a fully produced animated episode. The intended product is an autonomous creative production agent—not a manual animation editor or a conventional studio dashboard.

## Product direction

The user provides a story, script or episode brief. The agent is responsible for creative and production decisions: story breakdown, character design, locations, shot composition, dialogue, voice casting, animation direction, sound effects, music, captions, continuity checks and final assembly.

The target workflow is:

1. Understand the brief and establish the episode's creative direction.
2. Build a reusable character bible with stable visual identities and voice profiles.
3. Break the script into scenes and cinematic shots.
4. Generate character, prop and environment assets.
5. Generate character dialogue and narration with distinct voices.
6. Animate shots, including acting, expressions and camera movement.
7. Generate and place music, ambience and sound effects.
8. Create and synchronize captions.
9. Inspect continuity and render quality, repair failed shots, then assemble the final video.

The agent should make sensible creative decisions itself. The user should not have to manually choose every character, voice, effect or transition.

## Current implementation status

- FastAPI service and configuration.
- LLM-backed episode planning endpoint: `POST /api/v1/episodes/plan`, with a showrunner prompt for story structure, pacing, dialogue, camera direction and audio cues.
- Output normalization that maps common model variations (scene/shot naming, dialogue, subtitles and sound design) into the validated production schema.\n- Shot timing is scaled to cover the requested episode runtime while preserving relative pacing.
- `POST /api/v1/episodes/assets` converts a validated episode plan into a reusable visual asset bible: canonical character model-sheet prompts, deduplicated location background prompts, and per-shot composition/motion briefs with stable asset references. This is prompt/asset planning, not image generation.\n- `POST /api/v1/episodes/assets/upload` accepts a PNG, JPEG or WEBP image, validates it, normalizes orientation, converts it to PNG, trims existing transparent padding and creates a preview. It does not remove an opaque background or generate an image.
- `POST /api/v1/episodes/animate-character` accepts independently animated transparent PNG layers, with z-order, normalized pivot points (for example, a shoulder joint), and interpolated position/rotation/scale keyframes. It exports a silent 1280x720 MP4; this is layer-transform animation, not automatic character rigging or lip-sync.
- Character layers support reusable `wave`, `walk` and `idle` motion presets through `motion_preset`, with adjustable `motion_strength` (0–2). Presets add procedural movement on top of keyframed transforms.\n- `POST /api/v1/episodes/animate-still` renders a short MP4 from an existing uploaded still image using Pillow frame generation and FFmpeg H.264 encoding. Supported camera presets: `slow_zoom`, `pan_left`, `pan_right`, `ken_burns`. This provides camera motion only; it does not animate character limbs, faces or lips.\n- The legacy prototype agent now reads the same Gemini API key setting.\n- GitHub Actions CI runs the Python test suite and Ruff checks on pushes and pull requests.
- Planning errors preserve the upstream provider diagnostic while redacting the API key.
- Runtime capability report: `GET /api/v1/capabilities`, which distinguishes configured services from missing integrations.
- Provider-neutral contracts for image generation, speech synthesis, audio generation and shot rendering.
- Validated production blueprint models for character bibles, shots, dialogue, captions and audio cues.
- Existing experimental procedural 2D renderer remains available through the legacy `/api/v1/projects/render` endpoints.

**Important:** the episode planning endpoint currently produces a structured production blueprint. It does not yet generate image assets, voices, motion or a finished episode. Those require provider adapters and an execution/review loop, which are the next engineering milestones. The fallback plan is deliberately marked as a fallback and does not pretend to have generated production assets.

## Requirements

- Python 3.11+
- FFmpeg (for the legacy prototype renderer)
- An OpenAI-compatible LLM endpoint for rich episode planning

## Run

    python -m venv .venv
    # Windows: .venv\Scripts\activate
    # macOS/Linux: source .venv/bin/activate
    pip install -e .
    uvicorn app.main:app --reload

Open http://127.0.0.1:8000/docs.

## Configure the planning model

Copy `.env.example` to `.env` and configure Gemini's OpenAI-compatible endpoint:

    LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
    GEMINI_API_KEY=your_new_api_key
    LLM_API_KEY=
    LLM_MODEL=the_exact_model_id_enabled_for_your_project

`GEMINI_API_KEY` takes precedence; `LLM_API_KEY` may remain empty. Keep `.env` out of Git and never share screenshots that reveal the key. The model ID must be available to your Google AI Studio project and quota. The capability endpoint confirms that settings are present; a real planning request is required to verify provider access.

## Plan an episode

Send `POST /api/v1/episodes/plan`:

    {
      "brief": "Write or paste the episode scenario here...",
      "target_duration_seconds": 90,
      "language": "en",
      "visual_style": "stylized 2D cartoon"
    }

The response contains a character bible and a shot-by-shot blueprint, including dialogue, captions, camera direction and audio cues. For a 60-second episode, the planner is instructed to create roughly 8–12 story-driven shots; the exact count depends on the brief and model output.

## Prepare generated image assets\n\nUse `POST /api/v1/episodes/assets/upload` with multipart form fields `asset_id` and `file`. The endpoint returns media URLs, dimensions and processing notes. It accepts images up to 20 MB. This is the ingestion/normalization stage after an image provider creates or a user supplies an image; it is not a background-removal or AI image-generation service.\n\n## Architecture roadmap

1. **Production planning** — character bible, script breakdown, shot list and continuity constraints.
2. **Asset generation** — provider-neutral image generation for characters, props and environments, with reference images and consistency metadata.
3. **Voice and audio** — voice casting, TTS per character, narration, music and sound-effect generation/mixing.
4. **Animation execution** — a renderer adapter that turns shot plans and assets into actual motion; begin with a reliable 2D pipeline and keep interfaces ready for 3D.
5. **Agent runtime** — durable job state, tool calls, retries, checkpoints and user-visible progress.
6. **Visual quality control** — inspect generated frames, detect continuity defects and regenerate only failed shots.
7. **Final assembly** — timed captions, audio mix, transitions and MP4 export.

Generated code or untrusted media-processing tasks must run in an isolated, resource-limited worker—not inside the FastAPI process.

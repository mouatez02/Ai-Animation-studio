# Architecture and implementation status

## System overview

The repository currently contains a Python/FastAPI production backend and a small React/Vite interface. The backend exposes both a simple demo/render flow and a more extensive episode-production API. The React screen currently calls only the simple `/projects/render` and `/projects/render-demo` endpoints; it is not yet a control surface for the complete episode pipeline.

The system is an orchestrated set of services, not yet a persistent multi-project production platform. API requests invoke planning, generation, rendering and quality checks directly; durable job orchestration, project database persistence and a professional editing timeline are not established by the inspected implementation.

## Backend layers

### API and contracts

- FastAPI routes are registered in `app/api/routes.py`.
- Pydantic request/response models define episode plans, assets, speech, audio, shot composition, render requests, full-episode production and quality reports.
- `GET /api/v1/capabilities` reports provider configuration states. A configured provider is not proof that an end-to-end production request will succeed.

### Planning

- `EpisodeProductionAgent` plans an `EpisodePlan` from an episode brief.
- The planning adapter supports an OpenAI-compatible LLM configuration and deterministic fallback behavior.
- Plans include characters, shots, dialogue/narration timing, captions and sound-design cues. The result is validated data; arbitrary LLM-generated Python is not executed.

### Assets and image generation

- Asset planning builds reusable character, location and shot prompts from an episode plan.
- Asset upload validates and normalizes PNG/JPEG/WEBP inputs.
- Optional background removal uses `rembg` when installed.
- Image generation is integrated with a local ComfyUI server using an exported API-format workflow. The service can generate character reference sheets and location backgrounds and return shot-to-asset associations.
- Generated character reference sheets are not automatically rigged body-part layers. Segmentation, rigging and identity consistency across independently generated shots remain limited.

### Animation and shot rendering

- Still-image motion and layered 2D character animation are separate services.
- Layered character animation supports authored layers, keyframes, motion presets, face cues and approximate mouth/viseme overlays.
- A declarative Pillow vector-scene renderer provides a procedural alternative; it does not call an image/video generation provider.
- Shot composition combines backgrounds, character layers, face overlays and camera/motion transforms. Episode shot rendering applies the plan and generated assets to the shot list.
- FFmpeg encodes rendered media and assembles shot clips into an episode. The benchmark harness measures the composed-shot stage only.

### Speech, audio and lip sync

- ElevenLabs integration supports speech synthesis, batch narration/dialogue and timestamp-aligned speech for lip-sync workflows.
- Episode audio orchestration generates narration, per-character dialogue and shot-specific sound effects, then mixes them into an MP3.
- Lip-sync uses provider alignment data and a six-shape approximate viseme mapping. It is not language-aware phoneme recognition; Arabic and other languages require visual QA.
- Audio QC includes advisory speech continuity, track-balance and mixed-audio inspection. These checks do not establish semantic correctness or perfect audible delivery.
- The documented soundtrack policy is narration, character dialogue and SFX; background music is not part of the current production workflow.

### Full-episode orchestration and QC

`POST /api/v1/episodes/produce` invokes the full pipeline:
1. Plan the episode.
2. Validate plan integrity and audio/voice preflight.
3. Generate the visual asset pack.
4. Remove character-image backgrounds and run pre-render visual-asset and composition checks.
5. Produce narration, dialogue, SFX and lip-sync cues.
6. Render all shots.
7. Assemble the episode MP4 and SRT.
8. Inspect final render metadata/quality against the requested dimensions, duration and frame rate.

The orchestration reports intermediate QC results and output URLs. Its checks are a mixture of deterministic validation and advisory heuristics; they are not a substitute for human visual/story review. Cleanup is implemented for several failure paths, but this is not a general media-retention or garbage-collection system.

## Frontend status

The current `frontend/src/App.tsx` is an early-access single-screen interface. It can submit a text prompt or request a demo render, display the returned MP4 and offer a download. Navigation items for Projects, Assets and Settings are placeholders marked “Soon”. It does not yet expose episode planning, asset generation, character management, lip-sync controls, full-episode production, QC reports or timeline editing.

## Current output target and limitations

The full-episode request supports portrait output up to 1080×1920 at 60 FPS, and final QC can check the requested frame rate. Separate FFmpeg-backed integration tests have verified selected episode-assembly paths at 1080×1920/60 FPS. This is output metadata/assembly validation, not proof that the complete provider-to-final-video pipeline sustains real-time 60 FPS. The current shot-render benchmark also excludes external generation, audio production and full episode orchestration.

## Security and operational boundaries

- Provider credentials belong in environment configuration and must not be committed.
- ComfyUI and other provider services must be reachable from the backend and correctly configured.
- LLM output is treated as structured input and validated; generated arbitrary code is not executed.
- A future tool-using coding agent, if introduced, must run in an isolated worker with explicit filesystem/network boundaries, resource limits, timeouts and approval controls.
- Current API orchestration should not be described as a durable distributed job queue or persistent project database.

## Capability status and roadmap

| Area | Current status | Remaining work |
|---|---|---|
| Story/episode planning | Implemented API/service path | Evaluate story quality and continuity with representative scripts |
| Character and location assets | Prompt planning, upload, ComfyUI generation and cutouts | Asset browser, revisions, identity references and robust consistency |
| Character consistency | Reusable references and per-character voice assignments | Cross-shot identity enforcement and measurable visual consistency |
| 2D animation | Still motion, layered rigs, keyframes and face cues | Better rig authoring, automatic segmentation and visual validation |
| Scene direction | Shot prompts, composition inputs and camera/motion controls | Higher-level camera grammar and continuity tooling |
| Voice and audio | Narration, dialogue, SFX, mixing and aligned lip-sync | Pronunciation/phoneme QA, multilingual visual QA and optional music only if product direction changes |
| Model customization | Not implemented as a dedicated engine | Evaluate model-specific LoRA/control adapters only after provider contracts and consistency targets are defined |
| Editing studio | Basic prompt-to-demo/render UI | Project/asset workspace, timeline, preview controls and non-destructive revisions |
| Video production | Shot rendering, FFmpeg assembly, MP4/SRT and final metadata QC | End-to-end reliability, visual QA and target-hardware benchmarks |
| Quality assurance | Plan, asset, composition, audio and render checks | Story/visual identity assessment and human review loop |
| Production automation | Direct API orchestration and failure cleanup | Persistent jobs, retries, cancellation, progress and recovery |

## Recommended implementation sequence

1. Reconcile and stabilize API/data contracts across planning, assets, shot rendering, audio and final assembly.
2. Build persistent project/asset records and a durable job lifecycle before expanding the frontend.
3. Complete the studio UI around real backend workflows: project creation, asset review, generation status, preview and revision.
4. Define character identity references and acceptance metrics; then implement consistency controls supported by the selected image models.
5. Add model customization only when measured consistency gaps justify a model-specific adapter or fine-tuning workflow.
6. Add end-to-end tests with configured providers where feasible, inspect representative frames/audio, and benchmark the complete pipeline on target hardware.

Blender and Three.js are intentionally not part of the current architecture. Revisit 3D only if a concrete product requirement justifies the additional rendering/runtime path.

## Configuration

Use the environment variables documented in `.env.example` for LLM, ElevenLabs, ComfyUI and optional local dependencies. Keep credentials and downloaded model weights out of version control. Consult provider capability output and deployment configuration before assuming an integration is available.

# Project Context & Handoff

> Persistent source of truth for continuing development of **Ai-Animation-studio** across conversations.
> Last verified/updated: 2026-12-21.

## 1. Project identity and product vision

- Repository: [mouatez02/Ai-Animation-studio](https://github.com/mouatez02/Ai-Animation-studio)
- Primary branch: `main`
- Product: an agent-first AI animation production studio.
- Core goal: turn an episode brief or script into a professionally produced animated episode, from story planning and reusable character/location assets through shot composition, character acting, dialogue, sound effects, assembly, and final quality control.
- This is intended to become a complete production pipeline, not merely an animation utility library or a manual editor.

The production agent should progressively own:
1. Story and episode breakdown.
2. Character, location, prop and visual asset planning/generation.
3. Shot composition, staging, camera and lighting direction.
4. Character performance: body, face, gaze, expressions, gestures and lip-sync.
5. Dialogue/narration synthesis and scene-specific sound design.
6. Timeline management, continuity and episode assembly.
7. Professional export, validation and quality control.
8. End-to-end automation from script to editable production scenes.

## 2. Non-negotiable audio direction

**Final videos must contain character voices/dialogue, narration when appropriate, and sound effects (SFX) only. No background music or musical score.**

- Preserve distinct, stable voice assignments for recurring characters.
- Keep narration and dialogue aligned to the episode timeline.
- Synchronize mouth/viseme animation to actual dialogue audio as the pipeline advances.
- Use appropriate scene-specific SFX such as footsteps, doors, impacts, movement and laughter.
- Mix and QC voice, narration and SFX.
- Do not add music beds or wire music assets into final episode rendering.

Historical implementation note:
- PR #22 added generic speech-aware music-ducking capability to the mixer. It is generic infrastructure only and must not be used to add music to final videos.
- PR #23, which proposed an optional music bed in the full-episode pipeline, was explicitly closed without merging after the user clarified the no-music requirement. Do not reopen or merge it.

## 3. Current product implementation (verify before extending)

The README documents a growing FastAPI-based production backend, including:
- LLM-backed episode planning and normalized shot/dialogue/subtitle/sound-design output.
- Reusable character/location/shot asset prompt planning.
- Asset upload normalization and optional background removal.
- Local ComfyUI image generation and episode asset-pack generation.
- ElevenLabs speech synthesis, batch narration/dialogue synthesis and SFX generation.
- Still-image camera motion and layered character animation with procedural presets and timed facial cues.
- Shot composition and automatic shot rendering from generated assets.
- Audio mixing and muxing, episode assembly, shot transitions and subtitle output.
- Vector/procedural scene rendering.
- Audio controls including track/effect gains, fades and normalized SFX timing.
- Render quality inspection.

Do not assume every roadmap capability is already complete. Read the current code, schemas, tests and README before claiming a feature exists. In particular, distinguish prompt/asset planning from actual image generation, reference sheets from rig-ready separated layers, manual facial cues from audio-driven lip-sync, and shot assembly from fully autonomous composition.

## 4. Development roadmap

Use this as a direction, not as a claim that every stage is complete. Inspect the repository and identify the next highest-value, technically grounded increment.

1. **Character creation and rig preparation** — canonical model sheets, consistent reusable assets, layer segmentation, transparent parts and rig setup.
2. **Core character animation** — body, face, eyes, lips, hands, procedural movement and keyframe controls.
3. **Acting and performance** — emotion, expressions, gaze, blinking, gestures, interaction and coordinated multi-character staging.
4. **Scene production** — camera language, shot composition, angles, transitions, backgrounds, props and lighting.
5. **Audio production** — stable character voices, narration, dialogue timing, audio-driven lip-sync and rich SFX; no music.
6. **Production management** — episode/scene timelines, reusable assets, continuity, preview, revisions and editing workflow.
7. **Professional delivery and QC** — robust export presets, audio/video validation, loudness/peak checks, frame integrity and actionable reports.
8. **AI end-to-end orchestration** — convert a script into editable scenes and a finished episode, with explicit failure reporting and resumable stages.

## 5. Engineering workflow and quality gates

- Work proactively across multiple related improvements; avoid pausing for confirmation after every small step.
- Prefer cohesive, reviewable pull requests that group related changes.
- Inspect current `main`, relevant source files, tests and open PRs before starting work.
- Add or update regression tests for behavior changes and update README/API documentation when user-facing behavior changes.
- Run the most relevant tests when the environment permits; report exactly what was and was not run.
- Check GitHub Actions for the exact PR head SHA after pushing.
- **Never merge a PR until all required CI checks have appeared and passed.**
- If checks are queued, in progress or not yet visible, leave the PR open and re-check later. Never infer success from missing checks.
- After merging, verify the PR's merged state and merge commit, then continue to the next useful milestone.
- Never claim a change, test, CI run or merge succeeded without evidence from the tool result.
- Respect the user's no-background-music requirement in every final-render path and in documentation.
- Keep changes compatible with the existing API and tests unless a deliberate migration is documented.

## 6. Selected development history

- PRs #1–#13: initial full-episode test fixes; eased keyframes; procedural running gait; role-aware pose presets; smooth timed pose transitions; coordinated two-character staging; explicit and target-aware facing; timed head orientation and eye gaze; facial overlay fades; procedural blinks and closed-eye holds.
- PR #14: earlier stacked eye-gaze attempt closed without merging.
- PR #15: clean target-aware timed eye-gaze tracking, merged.
- PR #16: timed virtual camera moves, merged.
- PR #17: synchronized facial acting cues, merged.
- PR #18: aligned viseme timing stabilization, merged.
- PR #19: per-track audio fades and timeline bounds, merged.
- PR #20: earlier stacked shot-crossfade attempt closed without merging.
- PR #21: clean shot crossfade transitions, merged.
- PR #22: generic speech-aware music ducking support, merged; never use it to add music to final videos.
- PR #23: optional full-episode music bed, closed without merging by explicit user direction.
- PR #24: per-effect gain and fade controls, merged.
- PR #25: align SFX cue offsets to normalized shot timing, merged.
- PR #26: final render audio peak/mean analysis and silence detection, merged.
- PR #28: trailing-silence intervals closed at FFprobe media duration, merged.
- PR #29: audio/video stream duration mismatch detection, merged.
- PR #30: subtitle cue timing and continuity QC, merged.
- PR #35: episode plan integrity preflight utility, merged; initially standalone.
- PR #37: integrated episode plan integrity preflight before asset generation, merged.
- PR #38: integrated character/narrator voice configuration preflight before asset generation, merged. Merge commit: `f8df7247a1565485672d85c57481eea8ce0fb6da`. Python CI and Tests both passed.

## 7. Current audio and QC boundaries

- Full-episode audio is built from narration, character dialogue and story-specific SFX. Do not add music.
- The generic mixer still has a `music` track type for legacy/general use; it is not used by the full-episode audio orchestration.
- Audio preflight checks voice assignment presence and unknown character IDs before image/asset generation. It does not verify remote provider credentials or synthesize audio.
- SFX local cue start, duration and fade timing must be scaled consistently when shot durations are normalized to the episode timeline.
- Render QC validates audio presence, clipping/peak level, silence/trailing silence, stream duration alignment and subtitle timing when subtitle input is supplied.
- Distinguish a static QC report from a check enforced in the full production pipeline; verify integration before claiming a check blocks delivery.

## 8. Next development focus

Audit SFX cue timing against normalized shot durations. A local SFX cue's start, duration and fades are authored in shot-local time and should all scale by the same normalized-shot factor before the effect is generated and placed on the episode timeline. Preserve authored gain and permit intentional sound bridges across shot boundaries.

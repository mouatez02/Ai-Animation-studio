# Project Context & Handoff

> Persistent source of truth for continuing development of **Ai-Animation-studio** across conversations.
> Last verified/updated: 2026-12-20.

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

The following is a handoff summary of notable merged work. Confirm exact state on GitHub before relying on it:
- PRs #1–#13: initial full-episode test fixes; eased keyframes; procedural running gait; role-aware pose presets; smooth timed pose transitions; coordinated two-character staging; explicit and target-aware facing; timed head orientation and eye gaze; facial overlay fades; procedural blinks and closed-eye holds.
- PR #14: an earlier stacked eye-gaze attempt was closed without merging.
- PR #15: clean recreated target-aware timed eye-gaze tracking, merged.
- PR #16: timed virtual camera moves, merged.
- PR #17: synchronized facial acting cues, merged.
- PR #18: aligned viseme timing stabilization, merged.
- PR #19: per-track audio fades and timeline bounds, merged.
- PR #20: an earlier stacked shot-crossfade attempt was closed without merging.
- PR #21: clean shot crossfade transitions, merged.
- PR #22: generic speech-aware music ducking support, merged; do not use it to add music to final videos.
- PR #23: optional full-episode music bed, closed without merging by explicit user direction.
- PR #24: per-effect gain and fade controls, merged. Merge commit: `0b778a00ce3941fb87338f65ab576968a59d022f`.
- PR #25: align SFX cue offsets to normalized shot timing, merged after Python CI and tests passed.
- PR #26: final render audio peak/mean analysis and silence detection, merged on 2026-12-20. Merge commit: `f92e24a2585c17067b2e3bd3b14330c6adb018ce`. Python CI and tests passed.
- PR #28: trailing-silence intervals are closed at the FFprobe media duration, merged on 2026-12-20. Merge commit: `0c7f29d1ba7b0dffb004ab67457325e56e77f5ac`. Python CI and tests passed.
- PR #29: audio/video stream duration mismatch detection, merged on 2026-12-20. Merge commit: `61b0635298a34e24729544d24b5a118e01837b4a`. Python tests passed.
- PR #30: subtitle cue timing QC (valid, malformed and out-of-bounds SRT cues), merged on 2026-12-20. Merge commit: `47cb266` (short SHA).

## 7. Latest completed work

- PR #28 — Report trailing silence duration in final audio QC: merged on 2026-12-20. PR: https://github.com/mouatez02/Ai-Animation-studio/pull/28. Head SHA: `159890a0980601f6cda47ad0d5e71c0426615c07`. Merge commit: `0c7f29d1ba7b0dffb004ab67457325e56e77f5ac`. Python CI and tests passed. A terminal `silence_start` is now closed at the FFprobe media duration and reported with its measured duration.

## 8. Instructions for the next conversation / agent

1. Read this file first, then inspect the current repository state on GitHub.
2. Fetch the current `main` head and list/fetch all open PRs; do not assume the status in this handoff is still current.
3. PR #26, PR #28 and PR #29 are merged; continue with the next high-value QC and production improvements.
4. Respect the no-music audio policy in all final episode paths.
5. Once the active PR is safely merged, continue the roadmap with the next high-value production capability. Make multiple coherent improvements before asking the user to review.
6. Keep this file updated whenever a significant milestone is merged, a policy changes, or active PR status changes. Include the date and exact verified PR/commit details.
7. Report progress to the user in concise, technically accurate Arabic, with direct PR links and honest CI/merge status.

---
This file is the persistent project handoff. Treat live repository state and CI results as authoritative whenever they differ from this document.


## 9. Follow-up after PR #26

- Follow-up improvement: close trailing silence intervals at the FFprobe media duration. FFmpeg emits a final `silence_start` without a matching `silence_end` when silence continues to EOF; the QC report should calculate the final interval duration.
- Keep final soundtrack limited to narration, character dialogue and SFX.


## 10. Follow-up audio/video synchronization QC

- Current active work: compare FFprobe-reported audio and video stream durations when both are available.
- Report stream durations and their absolute difference; fail the QC check when the difference exceeds the configured duration tolerance. Skip this stream-level check if FFprobe omits either duration.
- Keep container duration validation separate and preserve the no-background-music policy.


## 11. Subtitle timing QC

- Current active work validates SRT timestamp lines, counts valid and malformed cues, and flags cues extending beyond media duration plus configured tolerance.
- Subtitle validation remains opt-in when a subtitle URL is supplied; do not require subtitles for every render.


## 12. Shot composition asset integrity

- Active work: strengthen pre-render shot composition QC so every staged character must have a safe, readable, non-empty cutout. Missing mappings/files, unsafe paths, unreadable images and fully transparent images are reported as failures rather than silently skipped.
- Severe frame clipping remains a failure. Moderate clipping and heavy overlap remain advisory because intentional interaction can overlap.


## 13. Subtitle continuity QC

- Adds reporting for overlapping subtitle cues and subtitle cues whose start timestamps move backwards relative to the preceding cue.
- Overlaps are informational because simultaneous captions may be intentional. Out-of-order cues fail subtitle timing QC to catch timeline ordering mistakes.


## 14. Episode plan integrity preflight

- PR #35 merged: added `app/services/plan_integrity_qc.py` with a non-mutating structural report for episode plans.
- Detects duplicate character and shot IDs, duplicate/unknown staged characters, acting cues without staged characters, dialogue speakers not staged, and dialogue/narration/caption timing beyond shot boundaries.
- SFX cues extending past a shot are advisory warnings to preserve intentional sound bridges.
- This service is a standalone preflight utility at this milestone; do not claim it is automatically enforced by the production pipeline until integration is implemented and tested.
- PR: https://github.com/mouatez02/Ai-Animation-studio/pull/35. Merge commit: `6b43ffd81f6cc3f4303d986a6111212935414848`. Python CI and tests passed.

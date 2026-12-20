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
- PR #25: align SFX cue offsets to normalized shot timing, merged after Python CI and tests passed.\n- PR #26: final render audio peak/mean analysis and silence detection, merged on 2026-12-20. Merge commit: `f92e24a2585c17067b2e3bd3b14330c6adb018ce`. Python CI and tests passed.

## 7. Active work at last handoff

### PR #26 — Add audio peak and silence checks to final render QC (MERGED)

- PR: https://github.com/mouatez02/Ai-Animation-studio/pull/26
- Branch: `feat/final-audio-quality-qc`
- Last known head SHA: `51339402d657afe8648407dc505b0969d6a7404e`
- Last observed state: open, not merged. CI had not yet been confirmed; do not merge until checks pass.
- Intended changes: expose audio peak/mean dBFS and silence intervals; use FFmpeg `volumedetect` and `silencedetect`; fail when peak reaches the -0.10 dBFS clipping threshold; report silence of at least two seconds below -50 dBFS as informational review data; add tests and README documentation.
- **Known issue to inspect before merge:** the PR diff showed regex patterns with doubled backslashes in raw strings (for example `r"max_volume:\\s*..."` in the displayed diff), which may match literal backslashes instead of whitespace/digits. Verify the actual file contents on the PR branch and correct the regex if needed.
- **Known test concern:** the shared `_configure` fake subprocess runner in `tests/test_render_quality.py` may not distinguish the new FFmpeg `-af` audio-analysis invocation from decode/frame-sampling calls. Inspect and repair the fixture so audio analysis receives realistic FFmpeg stderr, without breaking existing tests. Also verify whether the test's byte string contains actual newline characters or literal backslash-n sequences.
- After fixes, inspect the actual branch files, run relevant tests if possible, push changes, fetch workflow runs for the exact new head SHA, and merge only after all required checks pass.

## 8. Instructions for the next conversation / agent

1. Read this file first, then inspect the current repository state on GitHub.
2. Fetch the current `main` head and list/fetch all open PRs; do not assume the status in this handoff is still current.
3. PR #26 is merged; continue with the next high-value QC and production improvements.
4. Respect the no-music audio policy in all final episode paths.
5. Once the active PR is safely merged, continue the roadmap with the next high-value production capability. Make multiple coherent improvements before asking the user to review.
6. Keep this file updated whenever a significant milestone is merged, a policy changes, or active PR status changes. Include the date and exact verified PR/commit details.
7. Report progress to the user in concise, technically accurate Arabic, with direct PR links and honest CI/merge status.

---
This file is the persistent project handoff. Treat live repository state and CI results as authoritative whenever they differ from this document.
\n\n## 9. Follow-up after PR #26\n\n- Follow-up improvement: close trailing silence intervals at the FFprobe media duration. FFmpeg emits a final `silence_start` without a matching `silence_end` when silence continues to EOF; the QC report should calculate the final interval duration.\n- Keep final soundtrack limited to narration, character dialogue and SFX.\n
# Project Context & Handoff

> Persistent source of truth for continuing development of **Ai-Animation-studio** across conversations.
> Last verified/updated: 2026-12-26.

## Product direction

Build an agent-first AI animation production studio that turns an episode brief or script into editable, professionally produced scenes and a finished episode. The long-term workflow covers story breakdown, reusable character/location/prop assets, shot staging and camera direction, character acting, dialogue and sound design, timeline continuity, assembly, export and quality control.

## Non-negotiable audio policy

**Final videos contain character dialogue/voices, narration when appropriate, and sound effects (SFX) only. No background music or musical score.**

- Preserve distinct voice assignments for recurring characters.
- Keep dialogue, narration, lip-sync and SFX aligned to the normalized episode timeline.
- Mix and QC voice, narration and SFX only in the full-episode path.
- Do not add music beds or wire music assets into final episode rendering.
- PR #22's generic music-ducking infrastructure is not permission to add music. PR #23's optional full-episode music bed was closed without merging by explicit user direction.

## Current implementation (verify code before extending)

The FastAPI backend includes LLM-backed episode planning, reusable asset planning/generation, ComfyUI image generation, background removal, ElevenLabs narration/dialogue/SFX synthesis, layered character animation, timed acting/facial cues, audio-driven visemes, shot rendering, audio mixing, episode assembly, subtitles and render QC.

Do not overstate completeness: distinguish planned assets from generated assets, reference sheets from rig-ready layers, manual cues from audio-driven lip-sync, and shot assembly from autonomous scene composition.

## Roadmap

1. Character creation, canonical model sheets, layer segmentation and rig preparation.
2. Body/face/eyes/lips/hands animation and reusable motion.
3. Acting: expressions, gaze, blinking, gestures and interaction.
4. Scene production: camera, composition, transitions, backgrounds, props and lighting.
5. Audio: stable character voices, narration, dialogue timing, lip-sync and rich SFX; no music.
6. Production management: timeline, continuity, preview, revisions and editing.
7. Professional export and actionable QC.
8. End-to-end automation from script to editable scenes and finished episode.

## Engineering workflow

- Inspect current main, relevant source/tests and open PRs before changing code.
- Make cohesive changes with regression tests.
- Check workflows for the exact PR head SHA.
- Never merge until all required checks appear and pass.
- Verify merged state and merge commit after merging.
- Keep this file updated at significant milestones.
- Never claim tests, CI, integration or merge success without tool evidence.
- Preserve the no-background-music rule in every final-render path.

## Verified current checkpoint — 2026-12-26

- Current `main` is `d41a00ac407bf8a6038ff185e67c9221b3d62aa8`; PR #116 is merged and its post-merge Python CI run 51955543888 and Tests run 51955543837 both passed on that exact merge commit.
- PR #116 closes a ComfyUI timeout gap by best-effort deleting only the timed-out invocation's known pending prompt. It does not use global `/interrupt` and does not claim to stop a prompt already executing remotely.
- The full-episode endpoint still directly awaits a single in-process `produce_episode` sequence. There is no durable production/job record, persisted stage state, restart/resume mechanism, worker lease, or per-stage checkpoint manifest.
- Existing invocation-scoped cleanup, cancellation handling, preflight and QC are important foundations, but they do not provide restart recovery. Recalling `produce_episode` starts the pipeline again rather than resuming from a validated checkpoint.
- The repository currently has no database/ORM dependency or configured persistent database. Storage backend and migration strategy must be selected explicitly before implementing lifecycle persistence.
- **Next engineering milestone:** design and test a durable production record plus stage-attempt/checkpoint repository and recovery planner. Required states: `pending`, `running`, `completed`, `failed`, `cancelled`. Persist request/config snapshot, stage outputs and ownership, timestamps/errors, and exclusive worker lease/claim. Validate output existence/integrity before reuse; retry only the failed/incomplete stage; reject concurrent claims. Test process/repository re-instantiation, invalid/missing artifacts, retries, cancellation, stale leases and concurrency before connecting it to the full production endpoint.
- Keep the no-background-music policy unchanged: final audio remains narration/character dialogue/SFX only.

## Selected merged history

- PRs #1–#13: foundational full-episode fixes, eased keyframes, procedural gait, role-aware poses, smooth pose transitions, multi-character staging, facing, head orientation, gaze, facial fades and blinking.
- PR #14: earlier stacked eye-gaze attempt closed unmerged.
- PR #15: target-aware timed eye-gaze tracking.
- PR #16: timed virtual camera moves.
- PR #17: synchronized facial acting cues.
- PR #18: aligned viseme timing stabilization.
- PR #19: per-track audio fades and timeline bounds.
- PR #20: earlier stacked shot-crossfade attempt closed unmerged.
- PR #21: shot crossfade transitions.
- PR #22: generic speech-aware music ducking support; never use it to add music to final videos.
- PR #23: optional full-episode music bed, closed unmerged by explicit user request.
- PR #24: per-effect gain and fade controls.
- PR #25: SFX cue offsets aligned to normalized shot timing.
- PR #26: final render audio peak/mean analysis and silence detection.
- PR #28: trailing-silence intervals closed at media duration.
- PR #29: audio/video stream duration mismatch detection.
- PR #30: subtitle timing and continuity QC.
- PR #35: episode plan integrity preflight utility.
- PR #37: enforce plan integrity preflight before asset generation.
- PR #38: enforce character/narrator voice configuration preflight before asset generation; merged with Python CI and Tests passing.
- PR #39: scale SFX duration and fades with normalized shot timing; merged with Python CI and Tests passing. Merge commit: `228ff3e2ed6e6dfa3c3dc482173a2eb2137cc6f7`.
- PR #40: align dialogue, narration and generated lip-sync offsets with normalized shot timing; merged with Python CI and Tests passing.
- PR #41: align batched dialogue and narration offsets with normalized shot timing; merged with Python CI and Tests passing. Merge commit: `3807c2338eb72574a36d796ec6ed6cc5a5b831d8`.
- PR #42: enforce dialogue/narration continuity preflight for normalized shot boundaries, required voice mappings and duplicate same-speaker starts; merged after Python CI and Tests passed. Merge commit: `eee7d7ba839ca9b3d3b8ed4e4d9d713f73ebb6a2`.
- PR #43: post-synthesis FFprobe duration QC reports speech overlaps, long gaps and shot-boundary overruns. Initial CI exposed a full-episode test fixture missing the newly returned report field; fixture was corrected in the subsequent PR history.
- PR #44: complete same-speaker overlap sweep (including non-adjacent pairs), explicit intentional-overlap reporting, episode start/end boundary findings, and validation of finite timing/threshold metadata. Merged to `main` on 2026-12-21; merge commit `c8c8041212fa92aa1f33e6afc9f8ead5e8b4816b`. Latest PR #44 head passed Python CI and Tests.
- PR #45: integrated post-synthesis speech continuity QC into the standard (non-lip-sync) episode audio path, matching the existing lip-sync response. Merged on 2026-12-21; merge commit `7e8f993ee17be300a71c3ccbfeec23b3ce99c118`. Python CI and Tests passed on PR head `8407e9b0eca06c285bb2ea0295b3db36962bd5e2`.
- PR #46: preserved `allow_same_speaker_overlap` metadata through batched standard dialogue synthesis so post-synthesis QC can distinguish intentional overlaps. Merged on 2026-12-21; merge commit `9ef5413c5b84170b7aebeef15c0f5f56d721eac1`.
- PR #47: validated ElevenLabs character-alignment arrays before viseme generation and exposed alignment character count/end time. Merged on 2026-12-21; merge commit `334d41e83e708315e7717ad85bfec9fb7dded556`. Python CI and Tests passed.

## Current audio/QC boundaries

- Full-episode audio is narration, character dialogue and story-specific SFX only.
- The generic mixer retains a legacy/general music track type; the full-episode orchestration must not use it.
- Voice preflight validates that dialogue speakers have configured voices and that voice assignments do not reference unknown characters; it does not validate provider credentials.
- SFX start offsets, durations and fade envelopes are scaled from shot-local time to normalized shot time.
- In both the lip-sync full-episode path and batched speech synthesis, narration/dialogue start offsets scale by the normalized shot factor. Keep actual synthesized speech duration unchanged.
- Speech continuity preflight checks normalized shot-boundary placement, speaker voice presence and duplicate same-speaker start times before asset generation. Simultaneous different-speaker starts and narration/dialogue starts are advisory, because intentional overlap is valid.
- PR #43 adds post-synthesis FFprobe duration inspection for narration/dialogue clips, same-speaker overlap warnings, long speech-gap warnings and clips crossing normalized shot boundaries. Gap and overlap findings are advisory; the report is exposed in the full-episode response. SFX are not counted as speech coverage, and no music is introduced. PR #45 integrates the same post-synthesis speech report into the standard (non-lip-sync) episode audio path as well, normalizing generated dialogue track types and preserving shot-end metadata. A follow-up fix is adding the `allow_same_speaker_overlap` flag to batched synthesized dialogue results; without this propagation the standard path would default intentional overlaps to false even when the dialogue line was explicitly marked.
- The editorial-overlap follow-up adds an explicit per-dialogue-line `allow_same_speaker_overlap` flag. Marked overlaps are listed separately in the QC report rather than emitted as accidental-overlap warnings; unmarked overlaps remain warnings. The post-synthesis QC now checks every still-active earlier clip for each speaker (so a long clip overlapping multiple later clips is not missed), and reports speech starting before or extending beyond the episode timeline as advisory boundary findings. PR #44's follow-up commit `794ab8b9071bd70fdb17c420daffa9b190fd5d76` removed an unused `Path` import after the first Python CI run (217 tests passed, Ruff failed). The updated head `61c9e7a83052b49720955f1d6e74f985a593f0ef` subsequently passed both Python CI and Tests. The next hardening batch validates finite positive episode duration, finite non-negative QC thresholds, finite speech start times and finite shot boundaries; regression tests cover invalid numeric metadata.
- Render QC covers audio presence, peak/clipping, silence/trailing silence, stream duration alignment and subtitle timing when supplied.
- Distinguish a QC utility from an enforced production gate; verify integration before claiming it blocks delivery.

## Next development focus

- PR #53 locked the video/audio mux command contract with regression tests for input ordering, explicit stream mapping, video stream copy, AAC encoding, `-shortest`, fast-start MP4 output, response shape, missing FFmpeg and subprocess failure. Merged on 2026-12-21; merge commit `4dd7db9b1d2a263b3324103b37f5a4c65df33827`. Tests and Python CI passed.
- PR #54 adds regression coverage for mux request path restrictions and service-level rejection of missing rendered-video or soundtrack inputs before FFmpeg is invoked. Python CI and Tests passed on head `464463f0ced1bef8b8d113ea2c753a0d3334c5fc`; pending merge verification. This is tests/docs only and does not alter media behavior.

- PR #52 adds response-model contract validation for optional `measured_duration_seconds`: legacy responses may omit it, valid positive finite measurements are accepted, and zero/negative/non-finite values are rejected. This validates metadata only; it does not change audio bytes, requested duration or FFmpeg behavior.
- PR #51 adds optional FFprobe measurement of the encoded episode-mix file as `measured_duration_seconds`. The requested `duration_seconds` and FFmpeg `-t` output limit remain unchanged; probe absence/errors/invalid values omit the diagnostic rather than failing production. This measurement is not treated as proof of truncation or audible defects. Its CI follow-up corrected test stubs to distinguish FFmpeg from optional FFprobe, and hardened handling of incomplete probe output.
- PR #50 hardens the ElevenLabs timestamp adapter against structurally invalid but valid-JSON provider responses: the top-level response and selected alignment payload must be JSON objects. Regression cases cover array, string, null and non-object alignment payloads; no provider call or audio timeline behavior is changed.
- The standard batch synthesis path can opt into ElevenLabs `/with-timestamps` through the same voice ID, model ID and output format used by ordinary synthesis. The standard full-episode audio path requests this mode and returns per-track alignment character counts and provider alignment end times; the default batch helper remains backward-compatible when alignment is not requested.
- PR #49's initial CI run exposed that the HTTP JSON encoder correctly rejects a literal NaN before the adapter receives it; the malformed timestamp fixture now uses the provider-representable string `"nan"` to exercise the adapter's finite-number validation.
- PR #48 added the standard-path ElevenLabs timestamp adapter and a compatibility-safe per-track alignment response. Follow-up adapter-contract coverage exercises request URL/options, base64 audio persistence, normalized-alignment preference and rejection of malformed provider timing payloads. Its first CI run found a response projection that assumed optional mocked/legacy speech tracks always included an `order` field; the response now assigns a stable list index while projecting provider alignment.
- Provider alignment metadata is descriptive only: it does not change audio bytes, synthesized duration, track offsets, voice assignments or mixer behavior. Do not infer truncation from alignment end time alone, and do not treat alignment duration as measured media duration.
- The alignment-hardening batch validates provider character arrays for matching non-empty lengths, non-empty character strings, finite numeric non-negative timestamps, per-character start/end ordering and monotonic starts/ends before building viseme cues. It exposes alignment character count and alignment end-time metadata in the aligned-viseme response. This is alignment integrity validation, not a speech-truncation detector.
- ElevenLabs documents `POST /v1/text-to-speech/{voice_id}/with-timestamps` as returning base64 audio plus character-level alignment and accepts the same `model_id` and `output_format` used by the existing synthesis path. Standard synthesis has a separately tested adapter for that response shape. Do not infer truncation from clip duration or alignment end time alone because natural speaking rate and pauses vary. Preserve actual synthesized audio duration and stable character voice identity; keep final audio limited to narration, dialogue and SFX with no music.


## Audio input validation hardening

- PR follow-up explicitly rejects non-finite numeric values (NaN and infinities) in audio mix request duration and track timing/gain/fade fields. Regression tests cover non-finite track values and episode duration. This is input validation only: valid values, generated audio bytes, timeline offsets, fades, gains and FFmpeg command behavior remain unchanged.


## Failed media output cleanup

- The media mixer and video/audio muxer remove their generated destination file when FFmpeg returns a non-zero exit status, preventing incomplete output artifacts from being mistaken for completed media. Regression tests simulate FFmpeg writing a partial file before failing and verify that the partial artifact is removed. Successful output behavior and command construction are unchanged.


## FFmpeg process timeout handling

- Episode audio mixing now has a 600-second subprocess timeout; final video/audio muxing has a 900-second timeout. If either FFmpeg process exceeds its limit, the incomplete destination is removed and the service raises a clear runtime error rather than leaving a partial media artifact. Regression tests simulate timeout after partial output creation for both paths. Successful command and encoding behavior are unchanged.


## Episode assembly timeout and failed-output cleanup

- Episode assembly in `app/services/episode_render.py` now bounds the FFmpeg process to 1,200 seconds. A timeout removes the incomplete MP4 and raises a clear runtime error; a non-zero FFmpeg exit also removes the partial destination. The temporary concat manifest is removed in either case.
- Regression tests simulate timeout and non-zero exit after a partial MP4 has been written, assert the configured timeout, and verify both the partial MP4 and concat manifest are absent.
- This is failure-path resilience only. Successful encoding arguments, shot/crossfade timing, subtitle generation and audio mapping are unchanged. No background music is introduced.


## Atomic generated-audio persistence

- Standard ElevenLabs speech, timestamp-aligned speech and generated SFX now publish audio files atomically: bytes are written to a unique temporary file in the destination directory, flushed, then renamed to the final MP3 path.
- If writing or publishing fails, temporary and destination artifacts are removed before the error propagates. This prevents incomplete generated audio from appearing under a final asset URL.
- The change does not alter provider requests, audio bytes, voice assignments, timing, SFX mix policy or final-video audio policy.


## Atomic visual asset and preview publication

- Image ingestion and local background removal now encode the full-resolution PNG and its preview before publishing either file. Both payloads are staged in the destination directory and then renamed into place.
- If staging or publication fails, temporary files and any already-published member of that output pair are removed, preventing a failed request from leaving a partial asset/preview pair. The original source image is never included in rollback.
- Regression tests simulate failure on the second rename for both image preparation and background removal and verify cleanup. Image formats, dimensions, alpha handling, preview sizing and returned URLs remain unchanged.


## Grouped media persistence contract coverage

- Added direct tests for successful publication of a complete multi-file media set, rejection of empty/invalid filenames and non-bytes payloads, and cleanup when staging a later member fails before publication begins.
- These tests exercise the shared `persist_media_assets` helper independently of image-processing callers. They do not change media storage behavior or output URL contracts.


## Atomic viseme asset publication

- Procedural character lip-sync mouth assets are now encoded into memory first and published through the shared grouped-media persistence helper, rather than writing each of the six final PNG paths sequentially.
- If publication of any member fails, the helper removes staged files and any already-published members from that generated set. Existing viseme names, image dimensions, PNG/alpha output, and response URLs remain unchanged.
- Added a regression test that simulates failure during the second viseme-file publication and verifies that no partial generated set remains.


## Existing grouped-media destination protection

- The shared grouped-media persistence helper now rejects a batch before staging when any requested destination filename already exists. This prevents a failed replacement batch from deleting a previously valid generated asset during rollback, particularly for deterministic viseme filenames.
- Added a regression test proving an existing asset remains byte-for-byte intact and no sibling output is created when a batch collides with an existing destination.
- This is a collision-safety guard; generated payloads, filenames, image/audio formats, response URLs and successful first-time publication behavior remain unchanged.



## Race-safe grouped media publication

- Grouped media assets are now published with an atomic no-overwrite filesystem operation (os.link) after staging, rather than Path.replace. This closes the time-of-check/time-of-use window where another writer could create a destination after the preflight collision check and have its file overwritten.
- If a destination appears concurrently, publication fails with FileExistsError; rollback removes only destinations successfully linked by the current batch and preserves the concurrent writer's file.
- Regression coverage simulates a concurrent destination creation and a later publication failure, including cleanup of this batch's already-published members.
- This relies on staging and final destinations remaining in the same directory/filesystem, as implemented by the helper. Existing file formats, names, URLs and successful first-time publication behavior are unchanged.



## Partial media-staging failure cleanup

- The grouped-media persistence helper now registers each temporary destination for cleanup before opening or writing it. This ensures a write, flush or fsync failure during the current file's staging removes that partial temporary file as well as any earlier staged files.
- Added a regression test that forces fsync to fail after bytes have been written and verifies the staging directory is left empty.
- Successful publication, no-overwrite behavior, media bytes, filenames and response URLs remain unchanged.



## Ownership-safe grouped-media rollback

- Grouped-media publication records the device and inode of each staged file before linking it into its final destination.
- If a later publication fails, rollback compares each published destination's device/inode with the staged file identity and skips cleanup when a replacement is already visible at that check. This narrows the race window and preserves replacements observed by the check; portable Python filesystem APIs do not provide an atomic compare-and-unlink operation, so a final path-swap race remains.
- Added a regression test that replaces an already-published destination with a concurrent writer's file before forcing a later link failure; rollback must preserve the replacement and remove only the batch's remaining temporary files.
- Successful publication, no-overwrite semantics, generated media bytes, filenames and response URLs are unchanged.


## Media filename path-component validation

- Grouped-media persistence now rejects non-string names, empty names, the special path components `.` and `..`, embedded NUL bytes, and names containing path separators before creating or writing assets.
- This closes a validation gap where `..` passed the basename-only check and could resolve to the parent directory rather than a file inside the media directory.
- Added regression coverage for dot components and embedded NUL characters. Valid existing filenames and generated asset URLs remain unchanged.


## No-overwrite atomic generated-audio publication

- Generated audio persistence now validates its filename prefix and requires byte payloads before creating the media directory.
- Audio is staged under a unique temporary name and published with an atomic hard link, which fails rather than replacing an existing destination. This aligns audio publication with grouped visual-media no-overwrite behavior.
- Cleanup removes a published destination only when it still identifies the inode created by this call; temporary staging files are removed on publication failure.
- Added regression coverage for invalid prefixes, non-byte payloads, publication failure cleanup and a deterministic destination collision.
- Successful audio bytes, MP3 extension, caller-provided prefixes and returned path shape remain unchanged; no audio duration or mix behavior is modified.


## Static media symlink containment

- The /media StaticFiles mount now resolves its configured root directory once during application setup and explicitly sets follow_symlink=False.
- Added an ASGI regression test proving ordinary media files remain servable while a symlink inside the media root pointing to an external file returns 404.
- This hardens static-file containment without changing generated media URLs or the normal serving path for files stored under the configured media directory.


## Failed still-motion render cleanup

- The still-image motion renderer now removes its generated MP4 destination whenever frame delivery or FFmpeg completion fails, including non-zero encoder exits after a partial file has been created.
- Added a regression test with a simulated FFmpeg failure after writing a partial output and verified the render directory contains no incomplete MP4.
- Successful render command arguments, frame generation, duration, FPS, motion presets and output URL contract are unchanged.


## 60 FPS render input support

- Shot composition, layered-character animation and episode-shot render request models now accept frame rates from 12 through 60 FPS, matching the episode assembly request ceiling.
- Still-image motion rendering validates the same 12–60 FPS range and passes the requested rate to FFmpeg while calculating the corresponding frame count.
- This enables genuine 60-FPS frame generation in these paths when callers request it. Portrait 1080x1920 output defaults and request-driven layered-character canvas dimensions are documented in the later Vertical short-form output defaults section.
- No audio timing, synthesized speech duration, voice assignment, SFX policy or soundtrack behavior is changed.


## Vertical short-form output defaults

- Shot composition, episode-shot rendering, layered-character rendering, still-image motion and final episode assembly now default to a portrait 1080x1920 (9:16) canvas at 30 FPS, targeting TikTok and YouTube Shorts.
- Layered-character rendering now takes validated even width/height values from its request instead of using a fixed 1280x720 canvas, so its raster canvas and FFmpeg input dimensions remain consistent with the selected output profile.
- 60 FPS remains available as an explicit option; choosing it increases frame generation workload and should be used when motion is generated at that cadence. No automatic frame interpolation is claimed.
- Portrait defaults do not guarantee safe placement of every subtitle or subject; content-aware safe-area layout and platform-specific UI avoidance remain separate work. No audio duration or soundtrack behavior is changed.

- Shot-character and face-overlay placement coordinate bounds now accommodate the portrait canvas height and width.


## Vertical short-form safe-area geometry

- PR #73 introduces reusable normalized geometry primitives for portrait-video safe areas and subject bounding-box clamping. The default safe rectangle reserves 8% at the top, 20% at the bottom and 6% on each side as conservative initial margins for platform UI and captions.
- Insets are configurable and validated; non-finite values, inverted/empty regions and subjects too large to fit are rejected. Subject centers are clamped only when the full bounding box can remain inside the safe rectangle.
- These values are starting templates, not guaranteed current TikTok/YouTube UI measurements. This PR supplies tested geometry primitives only; it does not yet reposition rendered characters or burn captions into the video. Those integrations require asset-bound measurements and renderer-level implementation.


## Portrait caption and overlay placement follow-up

- The safe-area geometry layer now includes `clamp_rect_to_safe_area`, which relocates an already-measured normalized caption/overlay rectangle into the configured safe region without resizing it.
- The helper rejects rectangles that cannot fit and validates its input type. Regression tests cover no-op placement, edge clamping, custom insets, oversized overlays and invalid input.
- This remains a geometry primitive: actual font measurement, line wrapping, subtitle burn-in and renderer integration are not claimed by this change. Platform insets remain configurable conservative defaults pending visual verification against current app UI.


## Optional portrait-safe burned-in captions

- Episode assembly now accepts `burn_captions` (default `false`) to render timed SRT captions directly into the MP4 using FFmpeg's subtitles/libass filter. The existing downloadable SRT sidecar remains available.
- Caption styling uses bottom-center alignment and configurable frame-relative safe margins derived from output dimensions (6% horizontal margins and approximately 21.5% bottom margin), with a width-scaled font size. The filter is applied after shot concatenation or crossfades so captions remain on the final timeline.
- Burn-in requests require at least one caption cue. The response reports `captions_burned_in`. This is opt-in to preserve existing render behavior and clients; deployments must have FFmpeg built with the subtitles/libass filter. Actual font availability and platform UI overlap still require rendered visual QA.


## Character alpha-bound normalization

- Layered character composition now trims fully transparent PNG padding before scaling and rotation. This makes the visible artwork bounds, rather than the exported canvas padding, determine the rendered footprint.
- The layer pivot is transformed into cropped-image coordinates so attachment points remain stable after trimming. Left-facing mirroring uses the adjusted pivot; fully transparent assets remain unchanged.
- Regression tests cover centered and off-center pivots, transparent-only images, and portrait-frame placement.
- This is deterministic alpha-bound normalization, not semantic pose detection or automatic subject segmentation. Character placement remains authored through existing keyframes; this change does not infer ideal positions for a multi-character scene.


## Rendered character layer alpha-bound measurement

- The layered-character service now exposes a deterministic helper that measures one layer's visible alpha AABB after transparent-padding trim, scale, facing flip, rotation and pivot placement, normalized to the output frame.
- Fully transparent layers and layers entirely outside the output frame return no visible rectangle. Partially clipped layers return their in-frame visible intersection.
- This is per-layer raster geometry only. It does not combine rig descendants into a semantic character silhouette, infer character identity, or automatically reposition authored keyframes. Scene-level validation still requires an explicitly defined grouping/measurement policy.
- Regression tests cover normalized bounds, transparent padding plus rotation, and fully invisible/off-frame layers.


## Character-rig visible bounds aggregation

- Visible per-layer alpha rectangles can now be aggregated by root character using the existing parent-layer hierarchy.
- Descendant parts (for example, arms and heads) contribute to their root character's normalized axis-aligned bounds; independent roots remain separate.
- Fully invisible layers are ignored, and roots with no visible pixels are omitted.
- The aggregate is a conservative AABB union, not a pixel-perfect silhouette. Callers must supply transforms resolved for the frame being measured. The helper does not alter authored animation or validate scene overlap automatically.


## Rendered portrait composition diagnostics

- The character-animation service now has a frame-time validation helper that resolves rig transforms, applies the current interaction and facial acting offsets, measures visible bounds per root rig, and passes those bounds to the portrait safe-area/overlap validator.
- It reports deterministic warnings for root characters outside the safe area or overlapping another root character. It never moves or rewrites authored keyframes.
- Measurement remains an axis-aligned union of visible layer bounds. Facing overrides and eye-blink deformation are not included in this estimate, so final-frame visual QA remains necessary before publication.
- This is an explicit service helper; it is not yet a blocking render-request validation step.


## Portrait composition validation transform reuse

- When opt-in composition diagnostics are enabled during layered-character rendering, frame-time rig transforms and interaction/acting offsets are resolved once per frame and shared by the validator and frame compositor.
- The default path with diagnostics disabled does not perform the validation-only transform resolution.
- Regression coverage checks one transform resolution per rendered frame when enabled, no validation resolution when disabled, and pixel-for-pixel frame plus warning equivalence between shared-transform and independently resolved helper paths.
- This removes duplicate transform/cue evaluation from the opt-in validation path; it does not establish a measured end-to-end 60 fps rendering guarantee. Benchmarking at target resolution and frame rate remains necessary.

## Expected frame-rate render quality gate

- Final rendered-video inspection accepts an optional `expected_fps` target and a configurable `fps_tolerance` (default ±0.1 FPS).
- When supplied, the quality report adds a `frame_rate` check comparing FFprobe's measured average frame rate with the requested target. Omitting `expected_fps` preserves prior behavior and does not impose a frame-rate gate.
- Regression tests cover a 1080x1920, 60 FPS metadata case that passes and a 30 FPS output against a 60 FPS target that fails.
- This validates inspection logic against mocked FFprobe metadata; it is not an end-to-end render benchmark or proof of real 60 FPS production throughput. The episode assembly request supports up to 60 FPS, but actual output must be inspected and benchmarked.

## FFmpeg-backed portrait episode render integration coverage

- The GitHub Actions test workflow installs FFmpeg before running pytest, so the episode-render integration tests execute against real FFmpeg and FFprobe binaries instead of being skipped for missing dependencies.
- CI run 1167 completed successfully on commit 0650acd0901f7e8925f181824370d1cc77c9b6ea: 379 tests passed, with no skipped tests and one warning.
- The real integration test exercises episode assembly both with and without a transition, then probes the resulting MP4 and verifies 1080x1920 dimensions and an average frame rate of 60 FPS (within ±0.1).
- This confirms the tested episode-assembly paths produce probeable portrait 60 FPS files in CI. It is not a throughput benchmark and does not establish that every animation pipeline stage sustains real-time 60 FPS rendering.


## FFmpeg episode soundtrack integration coverage

- Added real FFmpeg/FFprobe episode-assembly integration coverage for the optional soundtrack path, parameterized across renders with and without a transition.
- The tests synthesize a short tone fixture, pass it through the actual episode renderer, and inspect the resulting MP4 streams with FFprobe.
- GitHub Actions run 1171 passed on commit 722514c017b5fd5d19395313a3b7a30de0b13096: 381 tests passed, no failures or skips, and one warning.
- The integration assertions verify 1080x1920 video, 60 FPS, an AAC audio stream, and the renderer's audio-included result for both assembly paths.
- This validates the tested soundtrack mux/assembly cases only. It does not add background music, change the project's dialogue/narration/SFX-only audio policy, or establish an end-to-end throughput benchmark or real-time 60 FPS guarantee.


## Portrait composition validator edge-case coverage

- GitHub Actions run 1175 passed on commit 96658d1ed62c9434dbed3ac902ebd3dfce103c56: 385 tests passed, no failures or skips, and one warning.
- Additional validator regressions confirm that edge-touching subjects are not classified as overlapping, a subject exactly on every safe-area boundary is accepted, empty input yields no diagnostics, and diagnostic ordering follows subject insertion order.
- The CI result validates the current automated test suite; it does not replace visual review of rendered animation or establish a real-time rendering throughput guarantee.


## Provider-alignment trailing-text advisory

- Standard narration/dialogue and lip-sync synthesis now retain the provider-aligned character text alongside existing alignment metadata.
- Post-synthesis speech QC compares normalized requested text with normalized provider-aligned text and reports a warning only when the aligned text is a materially shorter prefix of the requested text.
- This check is advisory and detects a suspected missing trailing suffix only. It does not prove audible truncation and does not detect arbitrary internal substitutions, omissions or pronunciation errors.
- Missing alignment metadata is treated as unavailable rather than as a failure. The audio bytes, voice assignments, timeline offsets, mixing behavior and dialogue/narration/SFX-only soundtrack policy remain unchanged.


## Documentation accuracy audit — 2026-12-21

- PR #86 added \`DEVELOPMENT_LOG.md\` and was squash-merged as \`7df87042cc03dc86bcd4f3487d1076bc913fec85\`.
- On PR #86 head \`90e191041b73f285effe4423a1cb56db0c4e380e\`, Python CI run 50898035476 and tests run 50898035409 both completed successfully.
- A follow-up README audit found and corrected two stale overview bullets that understated current episode audio mixing and lip-sync capabilities. The updated overview distinguishes approximate six-shape viseme mapping from language-aware phoneme recognition.
- The README correction is on branch \`docs/sync-readme-production-capabilities\` and has not yet been merged. Documentation-only change; no runtime test result is claimed for it.
- Remaining documentation sections require incremental review against actual endpoint/service behavior. Full end-to-end production validation and render-throughput benchmarking remain separate acceptance tasks.


## Full-episode portrait 60 FPS target correction — 2026-12-21

- The one-call `/api/v1/episodes/produce` request model previously limited FPS to 30 and height to 1080, preventing the target 1080x1920/60 FPS request despite broader limits in lower-level shot and assembly models.
- The orchestration also did not pass the requested FPS to final render QC. A focused branch now raises the full-episode model limits to 60 FPS and 1920px height, defaults to 1080x1920/60 FPS, and passes `expected_fps` to final QC.
- The full-episode regression test now exercises the portrait 60 FPS request and checks the final QC target. This is request/QC wiring coverage, not a real-time throughput benchmark or proof of visual quality.
- PR #88 was squash-merged into main as `877f17b0e17f07bd14a704294422168ef14fbc28`. The exact PR head `fa3535773851530de58722c37338a4b86aa0523f` passed GitHub Actions test and lint steps, including pytest with FFmpeg installed.



## Shot compositor static-asset preparation — 2026-12-21

- Branch `perf/cache-shot-assets-per-frame` prepares the covered background and static character/face-overlay transforms once per shot rather than repeating them in every frame.
- Character motion/rotation, cue activation, placement, camera transforms and alpha compositing remain per-frame operations. The uncached helper path remains available for compatibility.
- Pixel-equivalence regression coverage compares prepared and uncached composition for representative timed cues and motion. PR #89 passed Python CI run `50904098170` and tests workflow run `50904097823` on exact head `02f80a2dc6b0c64c37d345ddb25ed39b7301e10d`, then was squash-merged into `main` as `e8bfb0b4428faa60b2224f1567ae22f9c3932c46`. No measured speedup or sustained 60 FPS throughput is claimed; representative benchmarking remains outstanding.


## FFmpeg shot process lifecycle hardening — 2026-12-21

- PR #91 addresses the raw-frame streaming process lifecycle in `render_composed_shot`: FFmpeg stderr is directed to a temporary file to avoid an undrained pipe filling during frame writes, and the process is bounded by a 1200-second timeout.
- Timeout handling kills and reaps the child and removes partial output. A regression test covers this cleanup path.
- A follow-up review found that a wait-only timeout did not bound a potentially blocked write to FFmpeg stdin. The watchdog now starts before frame streaming and kills the child if the full operation exceeds 1200 seconds. All three GitHub Actions test checks passed on exact PR head `14f6213a92f0657e74bd25ca725560a1351346cb`.


## Shot-render watchdog blocked-stdin regression — 2026-12-21

- Added deterministic regression coverage for the watchdog firing during raw-frame stdin delivery, rather than only timing out in the later `wait()` call.
- The fake stdin write triggers the watchdog callback and simulates the broken pipe caused by child termination. Assertions cover kill/reap, timer cancellation, and partial MP4 cleanup.
- Test-only change; no production render or encoding behavior changed. All three GitHub Actions test checks passed on exact PR head `8e303b6f1843ce7ea01c2eb9ffc3cbe75c1b8807`. PR #92 was squash-merged as `5a5bce825cb8d6b4a9c731fc8535904adb973c28`.


## Shot-render benchmark harness — 2026-12-21

- Added `scripts/benchmark_shot_render.py`, a local benchmark that generates synthetic assets and invokes the actual FFmpeg-backed shot compositor.
- The default profile is a lightweight smoke run. A target profile can be selected with `--width 1080 --height 1920 --fps 60 --duration 5 --warmup 1 --iterations 3`.
- The JSON report includes elapsed times, median rendered FPS, real-time factor, output sizes, frame count, requested render profile, Python/platform and FFmpeg version.
- This measures the composed-shot stage only. It excludes planning, external asset generation, background removal, speech synthesis, audio mixing, multi-shot assembly and final QC.
- No benchmark has yet been executed on representative deployment hardware; the harness is tooling, not evidence of sustained 60 FPS throughput. Production rendering behavior and encoding settings are unchanged.


## Failed episode shot-render cleanup — 2026-12-21

- The full-episode orchestrator now removes successfully rendered partial shot MP4s when the shot-render stage reports failures or an incomplete shot count.
- Cleanup is restricted to the returned `/media/renders/` URLs, resolved direct-child MP4 paths under the configured render directory. It is best-effort and preserves the original failure.
- Tests cover safe deletion and rejection of traversal-shaped, unrelated and non-render URLs; symlink entries are rejected so cleanup cannot follow a link to another file.
- This is not a general media-retention system and does not address assets/audio left by failures in other pipeline stages. CI is pending for the dedicated PR.


## Episode output cleanup after subtitle-sidecar failure — 2026-12-21

- After FFmpeg succeeds, failure to write the downloadable SRT sidecar now triggers best-effort cleanup of the unique final MP4 and partial SRT generated by that render invocation.
- Cleanup errors are suppressed only to preserve the original sidecar-write exception. Existing shot inputs, audio assets and other render outputs are not targeted.
- A regression test simulates FFmpeg producing the final MP4 followed by a partial SRT write failure, and asserts that both invocation-owned outputs are removed.
- This does not introduce general media garbage collection or alter successful assembly, subtitle contents, encoding settings or output URLs.


## Final episode cleanup after quality-inspection failure — 2026-12-21

- If final render inspection raises or reports failed checks after assembly, the orchestrator now best-effort removes the final MP4 and SRT returned by that invocation.
- Cleanup is restricted to the expected media render MP4 and captions SRT direct-child paths; traversal-shaped URLs and symlink entries are rejected.
- Input shot clips, audio files, generated assets and unrelated final outputs are not targeted. Cleanup errors do not mask the original quality-inspection failure.
- Regression tests cover owned artifact cleanup and traversal/symlink rejection. CI and exact-head review are required before merge.


## Partial episode-audio generation cleanup — 2026-12-21

- Parallel dialogue and sound-effect generation now wait for all task outcomes and remove only successful sibling MP3 outputs when any sibling fails, preserving the original exception.
- Episode orchestration removes generated voice tracks if SFX generation fails, and removes voice/SFX tracks if subsequent track preparation, mixing or post-mix QC fails. The returned mixed output is included in cleanup when available.
- Cleanup is restricted to direct-child MP3 files under the configured audio directory; unsafe URLs, nested paths, traversal and symlink targets are rejected. Existing user audio and unrelated assets are preserved.
- Regression tests cover partial parallel speech/SFX failure and a downstream episode SFX failure. CI validation remains pending for the dedicated PR.


## Lip-sync episode partial-audio cleanup — 2026-12-22

- Lip-sync episode orchestration now cleans narration, dialogue, SFX and mixed MP3 outputs returned by the current attempt if a later stage raises.
- Cleanup reuses the strict `/media/audio/` direct-child filename validation and symlink/traversal protections. Cleanup remains best-effort and does not replace the primary exception.
- Regression coverage verifies cleanup after SFX-stage failure and preservation of unrelated user audio. This does not introduce general media garbage collection.

- **CI follow-up:** The lip-sync SFX-failure regression test patches `episode_audio.generate_episode_sound_effects`, the exact symbol resolved by orchestration, preventing accidental real SFX/mixer execution. Exact-head CI must pass before merge.


## Verified checkpoint — 2026-12-22

- PR #98 (lip-sync episode partial-audio cleanup) passed exact-head Python CI run `51078827332` and tests run `51078827427`; all jobs/steps succeeded. It was squash-merged as `9d2f7b15f047d1df6c9d708cfcc8b597247ff076`.
- The full-episode backend path includes planning, plan/audio preflight, ComfyUI asset-pack generation, background removal, visual-asset/composition checks, ElevenLabs narration/dialogue/SFX and aligned lip-sync, shot rendering, FFmpeg episode assembly, SRT output and final render QC.
- The frontend remains an early prompt/demo rendering UI. Project, asset and settings navigation entries are placeholders; the full-episode production workflow is not exposed there.
- The previous `docs/ARCHITECTURE.md` was stale and understated implemented capabilities. A separate documentation PR is reconciling it with the inspected API routes and services.
- Not yet implemented as a complete product capability: persistent project/asset management, professional timeline editing, durable background job lifecycle, robust cross-shot character identity enforcement, and a dedicated model-customization engine.
- Portrait 1080×1920/60 FPS is a supported output target and selected assembly paths have FFmpeg/FFprobe integration coverage. This is not evidence of sustained full-pipeline real-time 60 FPS throughput or publication-ready visual quality.


## Downstream episode failure cleanup — 2026-12-23

- Successful lip-sync audio production returns an internal list of generated voice, SFX and mixed MP3 URLs for rollback by its owning full-episode attempt. If downstream shot rendering, final assembly or final QC fails, full-episode orchestration best-effort removes those generated audio files and returned partial shot MP4s. PR #100 is merged as `200abe3e3ccc12099992171148702a48947ca710`.
- PR #101 adds invocation-owned PNG cleanup across partial asset-pack generation, cutout creation, visual/composition QC, audio production and downstream rendering. Cleanup is restricted to direct-child PNG files under the configured assets directory, rejects traversal, foreign URL prefixes and symlink entries, and preserves unrelated user images and successful outputs.
- PR #101 was squash-merged as `b028881a06942c3b714884e898e9ea69d1d7209e`. Exact-head tests run `51309232728` passed; post-merge tests run `51309460783` and Python CI run `51309461075` both completed successfully.
- Regression coverage includes partial asset-pack failure, visual QC failure after cutout creation, downstream shot-render failure, traversal rejection and symlink preservation. The test-only follow-up commit `26489d7328690f267b7b1c92fc4794f41ed992f1` is included in the merged PR head.
- This is failure-path cleanup, not a general media-retention or garbage-collection system.



## Aligned-viseme audio rollback — 2026-12-23

- Aligned speech MP3 publication now uses the atomic audio persistence helper instead of a direct file write.
- If viseme-run smoothing or cue construction fails after publication, only that invocation's generated MP3 is removed and the original exception is re-raised. Persistent character viseme artwork and unrelated user audio are preserved.
- Regression coverage forces a cue-smoothing exception after publication and verifies generated-audio cleanup plus preservation of a user MP3.
- Validation checkpoint: GitHub Actions tests run `51329622241` passed on commit `b388640bc1ed1df40470be5b9742fb483692b6da`, including `pytest -ra` and Python lint. Re-run checks after subsequent commits before merge.


## Dialogue synthesis cancellation cleanup — 2026-12-23

- Parallel dialogue workers register each generated MP3 path immediately after synthesis returns.
- If the parent dialogue synthesis is cancelled, completed invocation-owned MP3s are cleaned even though asyncio.gather does not return its result list. The original cancellation is re-raised.
- Ordinary synthesis failures use the same ownership registry. Cleanup remains restricted to generated direct-child MP3 paths and preserves unrelated user audio.
- Regression coverage cancels after one worker completes while another is pending, verifying cleanup and preservation behavior.
- Validation is pending exact-head CI and patch review.


## Episode asset generation cancellation cleanup — 2026-12-23

- Completed parallel asset workers register their generated image and preview URLs immediately after `generate_image` returns.
- If the parent asset-pack coroutine is cancelled, only registered attempt-owned PNG outputs are removed through the existing safe cleanup helper; the original cancellation is re-raised.
- Ordinary per-asset failures still produce partial results and do not trigger deletion of successful sibling assets.
- Regression coverage cancels after one worker completes while another remains pending, verifying removal of the completed image/preview pair and preservation of unrelated user files.
- Validation is pending exact-head CI and patch review.


## ComfyUI cancellation boundary — 2026-12-23

- The image-generation adapter now attempts a ComfyUI queue-delete request for the exact returned `prompt_id` when its local task is cancelled.
- It never invokes global `/interrupt`, which could stop another task on a shared ComfyUI instance.
- Queue deletion is best-effort and only removes work that remains pending; it does not promise to stop already-running generation.
- Cancellation before the submit response returns a `prompt_id` cannot be mapped safely to a specific remote prompt by this adapter.
- Mocked tests cover queue-delete success/failure, exact prompt targeting, and absence of global interrupt.
- Exact-head CI remains required before merge.


## Episode render temporary text write cleanup — 2026-12-23

- Temporary SRT and FFmpeg concat-manifest files are written through a helper that removes the exact generated path if a write fails partway through.
- The original write exception is re-raised; unrelated files and input media are not touched.
- Regression coverage simulates a partial file write followed by an I/O error and verifies removal.
- Existing FFmpeg output and timeout cleanup behavior is unchanged.
- Exact-head CI and final patch review are required before merge.


## Episode render cross-temp cleanup — 2026-12-23

- If concat-manifest creation fails after this invocation has already written a burn-in subtitle, the renderer removes both invocation-owned temporary files.
- The original concat write exception is preserved; source shot media and unrelated files remain untouched.
- Regression coverage simulates a partial concat write and verifies cleanup of both temporary artifacts.
- Exact-head CI and patch review are required before merge.


## Episode render FFmpeg launch failure cleanup — 2026-12-23

- If starting FFmpeg raises an `OSError` after a partial final MP4 has appeared, the renderer removes only its unique output path and re-raises the original error.
- Existing temporary concat and burn-in subtitle cleanup remains in the `finally` block.
- Regression coverage verifies partial output removal and source-shot preservation.
- Exact-head CI and final patch review are required before merge.


## Sound-effect batch cancellation cleanup — 2026-12-23

- SFX generation now maintains an invocation-owned list of completed generated paths.
- If the batch is cancelled after one cue has published audio while another cue is pending, completed owned files are cleaned and cancellation is re-raised.
- Ordinary worker-failure cleanup uses the same ownership list.
- Regression coverage verifies cleanup of a completed cue and preservation of unrelated user audio.
- Exact-head CI and final patch review are required before merge.


## ComfyUI submission cancellation race — 2026-12-24

- Each image-generation submission carries a unique ComfyUI `client_id`.
- If cancellation occurs before the submission response yields a `prompt_id`, the adapter inspects the pending queue and deletes only entries whose `extra_data.client_id` matches the current invocation.
- When `prompt_id` is already known, direct prompt-ID deletion remains in use.
- Cancellation cleanup uses a fresh HTTP client after the generation request context exits.
- The adapter never uses global `/interrupt`; a job already running may continue on a shared ComfyUI server.
- Regression coverage verifies that cancellation during submission deletes the matching pending job and preserves another client's queued job.
- Exact-head CI and final patch review are required before merge.


## Shot compositor BaseException cleanup — 2026-12-24

- FFmpeg shot composition now kills and reaps its process and removes its attempt-owned partial MP4 for `BaseException` paths, not only ordinary `Exception` failures.
- The original exception is re-raised; watchdog timeout reporting remains unchanged.
- Regression test injects `KeyboardInterrupt` during frame composition and checks process reaping and partial-output cleanup.
- Exact-head CI and final patch review are required before merge.


## Asynchronous final episode assembly — 2026-12-24

- Added `render_episode_async` using asyncio subprocess APIs so final FFmpeg assembly no longer blocks the event loop in the full-episode production path.
- On cancellation or timeout, the child process is killed and reaped; attempt-owned partial MP4 and temporary concat/burn-in files are cleaned.
- The synchronous `render_episode` wrapper remains for compatibility; async orchestration uses the async entry point.
- Regression coverage checks event-loop responsiveness, cancellation cleanup, preservation of source shots, and existing timeout/failure paths.
- Exact-head CI and final patch review are required before merge.


## Episode asset worker cancellation ordering — 2026-12-24

- Episode asset generation now retains explicit worker tasks.
- On cancellation or orchestration failure, unfinished workers are cancelled and all workers are awaited before local output cleanup. This ensures outputs registered during worker cancellation are included in cleanup.
- A regression test exercises a late-output registration race and verifies completed and late attempt-owned files are removed.
- Unrelated files remain protected by the existing URL ownership and media-storage cleanup validation.
- Exact-head CI and patch review are required before merge.


## ComfyUI timeout queue cleanup — 2026-12-24

- The image-generation timeout path best-effort deletes its own prompt from ComfyUI's pending queue.
- Cleanup failure does not mask the timeout error; the global `/interrupt` endpoint is not used.
- This only removes prompts that remain pending, not jobs already executing remotely.
- Regression coverage checks exact prompt-ID deletion and absence of global interruption.
- Exact-head CI and final patch review are required before merge.


## Durable production-state implementation checkpoint — 2026-12-26

- PR #117 is merged as `031da2beb107bee10e8645ec0152736c762aa9d9`. It records the PR #116 merge, successful post-merge CI, and the durable recovery design direction.
- A first isolated implementation slice is now on branch `feat/durable-production-state-store`: `app/services/production_state.py` provides SQLite persistence, request snapshots/fingerprints, production and stage-attempt states, atomic worker claims, expiring leases, stale-worker fencing, retries, cancellation and result persistence.
- Tests in `tests/test_production_state.py` cover store recreation, claim exclusivity, stale leases, abandoned-stage closure, retry history, finish guards, cancellation and invalid inputs. The first test run found two test/decoder issues; both were corrected. A subsequent review also fixed nullable internal storage fields leaking from the production-record decoder and added assertions. Fresh exact-head CI is pending; no pass is claimed yet.
- This slice does **not** change `POST /episodes/produce` and does not yet resume media generation. A completed stage checkpoint is not reusable until a later recovery planner verifies every required artifact safely (existence, expected location/type, and integrity metadata where available).
- SQLite is a single-host persistence choice for this first implementation; do not run multiple hosts against a shared network filesystem. A durable local volume and explicit database-path configuration are required before deployment.
- **Next:** pass exact-head CI and review transaction/lease edge cases; then implement the deterministic checkpoint recovery planner and artifact validation before integrating the repository into the episode orchestrator.


## Verified durable state and recovery planner checkpoint — 2026-12-26

- PR #118 merged to `main` as `c47ada6146616b19e95a87528f64505be963b898`. Exact-head Python CI and Tests passed, and post-merge Python CI and Tests passed.
- The SQLite state store is now on `main`: production request snapshots/fingerprints, explicit production state, stage-attempt history, atomic worker leases, stale-worker fencing, retries, cancellation and result persistence.
- A follow-up branch `feat/production-checkpoint-recovery-planner` adds an isolated planner. It validates file artifacts under the configured media root using relative-path safety, symlink rejection, exact size and SHA-256. It reuses only a valid completed prefix and invalidates the first invalid stage plus every downstream stage.
- The planner is not yet integrated with `produce_episode`; no claim of restartable media production is made. File-backed stage outputs must carry an `artifacts` manifest containing relative `path`, `size_bytes`, and `sha256`.
- Current planner PR tests/CI are pending; do not merge before exact-head validation.
- **Next:** Map real pipeline stages to stable names and checkpoint output manifests; then integrate the store and planner through a new durable production execution path, with tests proving that restart resumes only after validating persisted artifacts and that duplicate workers cannot execute the same production.


## Current checkpoint — 2026-12-26 (after PR #119)

- PR #119 merged as `c6ff923492134bce0ff54c49ec1ef76986233f6c`; exact-head Python CI and Tests passed. The artifact-validated recovery planner is now on `main`, but is still isolated from `produce_episode`.
- Follow-up review found that SQLite's connection context manager does not close connections. A focused fix branch now routes all repository connection scopes through a context manager that commits/rolls back and always closes handles. The first CI run caught ten remaining raw call sites; all were corrected, and fresh exact-head CI is pending.
- Do not integrate restart recovery until the connection-lifecycle fix passes and stable per-stage input/output contracts are defined.


## Verified status after PR #120 — 2026-12-26

- Main commit `4b37a2568849b42c4d48c16324a647c9ae75de56` has successful post-merge Python CI and Tests.
- The durable SQLite store and artifact-validated recovery planner are present on main, but `produce_episode` and `/episodes/produce` still use the original linear path; actual restartable production is not implemented yet.
- Pipeline inspection identified a lease-duration hazard: synchronous shot rendering can block the asyncio event loop, so a coroutine-only heartbeat would not renew the lease during rendering.
- Branch `feat/production-worker-lease-heartbeat` adds a dedicated-thread lease heartbeat with fail-closed checks and focused tests. Its first CI run found 3 lifecycle/test failures (444 passed); the implementation and test were corrected, and fresh exact-head CI is pending. It is not integrated yet.
- Before production integration: use a durable production ID, claim exclusive worker ownership, run the heartbeat, validate checkpoints at each stable stage boundary, and fence all writes after lease loss. Preserve legacy API behavior until end-to-end interruption/restart tests pass.


## Latest verified milestone — PR #121 merged

- PR #121 merged as `3319437215f17e5a383c4954e41ba7b007b7abd3`. Final PR head `89c05147c9b84ab536e3f33e263448336e089410` passed Python CI and Tests.
- Main now contains the dedicated-thread ProductionLeaseHeartbeat, which is necessary because synchronous shot rendering can block the asyncio event loop. Renewal failure is surfaced by assert_alive(); callers must check it between stages.
- The heartbeat is not yet integrated with produce_episode. Durable state storage and artifact validation are also still separate from the live pipeline. Do not claim production restart is implemented yet.
- **Next implementation:** create an opt-in durable execution runtime and endpoint. It must own the production ID and worker lease, renew the lease in the background, record every stage attempt, validate artifact checkpoints before reuse, and persist final completion/failure. Preserve the existing /episodes/produce behavior until end-to-end crash/restart tests pass.


## Next durable-production milestone — checkpoint contracts

- PR #121's lease heartbeat is merged and its exact-head CI passed.
- Branch feat/production-stage-checkpoint-contracts defines eight stable ordered episode-production stages and a versioned checkpoint payload.
- Checkpoint artifacts are derived from local /media URLs and include media-root-relative paths, byte sizes and SHA-256 hashes. Checkpoint reads reject wrong schema/stage, missing/tampered files, unsafe paths and symlinks.
- This is a contract layer only; it is not yet integrated with produce_episode. Do not claim restartable production.
- Next: implement an opt-in executor around the SQLite store, lease heartbeat, stage registry and recovery planner; then add a separate durable API endpoint and crash/restart integration tests without changing the legacy endpoint.


## Latest verified milestone — PR #122 merged

- PR #122 merged as `30b929b17a1561d477f2a1e71ff1168e7dad8838`; final PR head `dd6128817e94f5e19c38ea481d86714dd2b9e83d` passed Python CI and Tests.
- Main now has: durable SQLite production/stage state, artifact-validated recovery planning, dedicated-thread lease heartbeat, and versioned stage checkpoint contracts for the eight current production stages.
- All four are still building blocks, not a completed durable pipeline. None has yet been integrated end-to-end into `produce_episode`; the existing production endpoint remains on its original linear execution path.
- **Next:** Build the durable execution coordinator and opt-in API route. It must claim exclusive worker ownership, heartbeat, checkpoint each stage, restore only verified artifacts, and persist terminal state. Prove interruption/restart and duplicate-worker fencing in integration tests before changing the legacy endpoint.


## Current milestone — durable execution coordinator under review

- Main includes the SQLite state store, recovery planner, threaded lease heartbeat and versioned eight-stage checkpoint contracts.
- Branch `feat/durable-production-executor` adds a generic coordinator that claims work, starts heartbeat renewal, reuses only verified earlier checkpoints, records each attempt, supports sync/async stage handlers, and persists completion/failure.
- Tests cover successful execution, failure at a stage followed by resume without repeating earlier completed stages, async handlers and registry validation. First full CI reported one incorrect resume-test assertion (462 passed); the assertion range was corrected and fresh exact-head CI is pending.
- Important boundary: the coordinator is not yet wired to concrete episode-generation stage adapters or a public API route. Actual full-episode crash/restart is not yet proven.
- Next: exact-head CI, then opt-in durable API/status routes and adapters. Keep legacy `/episodes/produce` unchanged until real provider interruption and media artifact recovery tests pass.


## Latest verified milestone — PR #123 merged

- PR #123 merged as `199b3895bb24b346b531a159b651f4d9cda4786b`. Its final PR head `f4294114cb1a3e2aa9267c9ef1c37d9be16772df` passed Python CI and Tests.
- Main now includes a generic `DurableProductionExecutor`: exclusive worker claim, threaded lease heartbeat, recovery planning, verified checkpoint reuse, per-stage attempts, sync/async handlers, and durable terminal state.
- Tests verify eight-stage completion and recovery after a simulated audio-stage interruption without rerunning earlier successful stages.
- **Not yet complete:** the executor is not wired to the real `produce_episode` pipeline and no durable API endpoint exists yet. Do not describe production as fully restartable.
- Post-merge CI on merge commit `199b3895bb24b346b531a159b651f4d9cda4786b` is running.
- Next: opt-in durable create/status API, concrete adapters for real episode stages, and end-to-end interruption/restart tests. Keep legacy `/episodes/produce` unchanged until those pass.


- Post-merge validation for PR #123 completed successfully: Python CI run `51958710380` and Tests run `51958710377` passed on main commit `111277e98d30e4bbb1f4f4c5676529159b263e80`.


## Current milestone — concrete episode stage adapters under review

- Main has the durable executor and versioned eight-stage checkpoint contracts; PR #123 and post-merge CI passed.
- Branch `feat/episode-stage-adapters` maps actual episode services into the eight registered durable handlers: planning/preflight, ComfyUI assets, cutouts/QC, audio, shot rendering, final assembly and QC.
- The existing legacy `produce_episode` and `/episodes/produce` are unchanged.
- Local media URLs (including generated cutouts) are retained in stage outputs for SHA-256 checkpoint validation.
- This adapter layer is not yet exposed by an API and has not yet passed end-to-end provider/restart tests. Initial exact-head Python CI and Tests passed; a subsequent diagnostic-path type correction was made and needs fresh CI before merge. Failed provider calls may leave orphaned partial files.
- Next: exact-head CI, then a separate opt-in durable create/status API and endpoint/restart tests. Keep the legacy route untouched.


## Latest verified milestone — PR #124 merged

- PR #124 merged as `049f503f33c38838a555de4c81a2f626e2e2db49`; final PR head `8663d3c86a0c5f6442d76778173d94e8c06f668c` passed Python CI and Tests.
- Main now includes concrete handler adapters mapping real episode services to all eight durable stage contracts: planning/preflight, ComfyUI assets, cutouts/visual QC, audio, shot rendering, final assembly and final QC.
- Generated asset, cutout, audio, shot and final media URLs are retained for checkpoint artifact hashing.
- **Not yet complete:** no API route or background worker invokes these adapters. End-to-end provider restart and real media recovery remain unproven. The legacy `/episodes/produce` route remains unchanged.
- Next: opt-in durable job API, process-lifecycle-safe worker with startup recovery, status polling, concurrency controls, and simulated process restart tests before production enablement.

- Post-merge validation for PR #124 passed: Python CI run `51960360963` and Tests run `51960360909` on main commit `19155240f1f15ab422ad2aea5239701435990d7a`.


## Current milestone — opt-in durable episode job API under review

- Main includes the durable executor and real eight-stage episode adapters (PR #123/#124 merged with passing CI).
- Branch `feat/durable-episode-api` adds a persisted create/status/resume API:
  - `POST /api/v1/episodes/production-jobs`
  - `GET /api/v1/episodes/production-jobs/{id}`
  - `POST /api/v1/episodes/production-jobs/{id}/resume`
- The request is stored in SQLite; stage attempt history, current stage, result and error are exposed through status.
- Resume refuses active worker leases and delegates verified checkpoint reuse to the durable executor.
- Legacy `/episodes/produce` remains unchanged.
- **Operational limitation:** execution currently uses FastAPI BackgroundTasks (process-local). After a process crash, checkpoints remain but the user must explicitly resume after lease expiry; no automatic startup requeue or dedicated multi-process worker exists.
- Exact-head CI is pending. Do not merge until Python CI and Tests pass.


## Latest verified milestone — PR #125 merged

- PR #125 merged as `89b60c4fec9a582351ff33268c1a83dacc735afc`.
- Its exact PR head `6d8d8b542eee174205f0aad0b39450c24d671fa9` passed Python CI and Tests.
- Main now exposes opt-in durable episode job create/status/resume endpoints backed by SQLite and the eight real stage adapters.
- The legacy `/episodes/produce` endpoint remains unchanged.
- **Operational boundary:** execution uses process-local FastAPI BackgroundTasks. Persisted checkpoints can be resumed explicitly after lease expiry, but automatic startup recovery and dedicated multi-process worker scheduling are not implemented. Do not claim automatic crash recovery.
- Post-merge Python CI on merge commit `89b60c4fec9a582351ff33268c1a83dacc735afc` is queued.
- Next: single-owner worker lifecycle, startup recovery, bounded concurrency, idempotent dispatch, and process-restart integration tests before production rollout.


## Latest verified milestone — PR #126 dedicated worker merged

- Added a standalone polling worker started with `python -m app.services.production_worker`; it is separate from the API process and supports graceful shutdown.
- API job creation now persists work without FastAPI BackgroundTasks. The worker discovers pending jobs and expired leases; explicit resume requeues failed jobs, while expired running leases are recovered by the next atomic claim. Failed jobs are not automatically retried.
- SQLite lease claiming remains the authority for exclusive job ownership. Per-process concurrency is configurable; aggregate concurrency across multiple worker processes is not globally capped.
- Recovery is lease-expiry based and reuses verified completed stage checkpoints. External provider side effects are not guaranteed exactly once after abrupt termination.
- Deployment assumption: one dedicated worker process on the same host/filesystem as the SQLite database. Multi-host coordination is not claimed.
- PR #126 merged as `93d4238a45c489217a011f6c00ab8dc0f0c216bc`; exact-head Python CI and Tests passed, and both post-merge workflows passed on `main`.
- Live deployment and real provider interruption/restart have not been exercised. Legacy `/episodes/produce` remains unchanged.



## Latest verified validation — PR #127 process restart integration merged

- Added a subprocess test that runs the durable coordinator, fails at audio, exits the first Python process, then resumes from the same SQLite database in a second process.
- Assertions verify completed stage handlers are not rerun, the failed stage is retried, later stages complete, and the production reaches completed.
- Scope is process-boundary recovery using deterministic handlers, not real provider interruption or SIGKILL of a live production worker. External provider side effects are not proven exactly-once.
- PR #127 merged as `d70d857fa0692b454845bed8d2873daedcca08fb`; exact-head Python CI and Tests passed, and both post-merge workflows passed on `main`.


## Current follow-up — worker discovery hardening (2026-12-27)

- Fixed bounded polling starvation by excluding locally active production IDs in the SQLite candidate query with parameterized placeholders.
- Uncaught worker-task exceptions are now logged when task bookkeeping is cleared.
- Regression tests cover exclusion semantics and later-job discovery. PR and exact-head CI validation are pending.
- Cross-process exclusivity continues to depend on transactional SQLite lease claims; exactly-once external provider effects are not claimed.


## Current validation — cross-process worker ownership

- Added a true multiprocessing race test for two Python processes claiming one production in the same SQLite database; the expected result is one successful claim and one conflict.
- Added explicit stale-owner fencing coverage after lease expiry and replacement claim.
- This verifies local SQLite lease exclusivity and state-write fencing only; real provider side effects remain outside the test boundary. Exact-head CI is pending.


- PR #129 merged as `b619c2f638e4478e141bc2468fdda61f181a75ce`; exact-head Python CI and Tests passed, and both post-merge checks passed. Cross-process SQLite lease exclusivity and stale-owner stage-write fencing now have multiprocessing/state regression coverage. Real provider interruption and exactly-once external effects remain unverified.


## Worker shutdown and lease-renewal hardening — 2026-12-27

- The polling worker now refuses new dispatch once its stop event is set, including direct run_once() calls after shutdown begins.
- Added lifecycle tests proving active work is drained before serve() returns, queued work remains pending, and a pre-stopped worker performs no initial dispatch.
- Added an executor regression test with a synchronous stage longer than the configured lease; a competing claimant remains fenced while the dedicated heartbeat thread renews ownership.
- These are deterministic local tests. They do not send OS SIGTERM/SIGINT to a live worker subprocess, test real media providers, or guarantee exactly-once external side effects. Exact-head CI is pending.


- PR #130 merged as 2168b0b26c68461290a2199dbd91103828981b76. Exact-head Python CI run 52089715832 and Tests run 52089715919 passed; post-merge Python CI run 52089849185 and Tests run 52089849191 also passed on the merge commit.
- The worker now declines dispatch after stop is requested, and regression tests cover draining active work, leaving queued work pending, and heartbeat renewal across a synchronous stage longer than the lease. OS-level signal delivery to a live worker subprocess remains untested.

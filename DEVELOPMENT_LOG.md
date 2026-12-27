# Ai-Animation-studio — Development Log

This file is the durable, chronological record of engineering work. Add an entry for every meaningful change, investigation, test run, decision, rollback, and merge. Never describe a check as passing unless its result was observed.

## Working rules

- Inspect the current `main` state before changing code.
- Make one focused change per branch/PR where practical.
- Record the problem, root cause (when confirmed), files/systems affected, implementation, tests, CI run/commit, outcome, and known limitations.
- Run relevant regression tests and inspect the exact PR head's CI before merge.
- Do not merge broad or stale branches merely to close old work.
- Preserve existing behavior unless a deliberate change is documented.
- Distinguish mocked/unit validation from real integration tests and performance benchmarks.
- Keep unresolved items visible; do not label the project fully stable until end-to-end acceptance criteria pass.

## 2026-12-21 — Documentation baseline and current project checkpoint

### Repository checkpoint

- Repository: `mouatez02/Ai-Animation-studio`
- Baseline main commit reported by the preceding GitHub work session: `f8a9f2676558ef6afc35a20362edb36b0f880c1c`.
- Existing project notes are maintained in `PROJECT_CONTEXT.md`; this log is the chronological companion and must be updated alongside that context when meaningful work is completed.

### Work recorded from the preceding session

- PR #84: composition/character-rig diagnostics work was merged. The recorded scope included opt-in character composition validation and diagnostics. Do not infer full visual correctness from helper-level tests.
- PR #85: provider-aligned speech text retention and advisory trailing-text coverage checks were merged. The check compares normalized requested text with provider-aligned text and warns about a materially shorter trailing prefix. It is advisory, not proof of audible truncation; it does not detect arbitrary internal substitutions or omissions.
- Earlier audio QC work in the project context includes pre-/post-mix checks and speech continuity/track-balance inspection. Preserve those paths when making future audio changes.
- Prior CI notes in `PROJECT_CONTEXT.md` document real FFmpeg/FFprobe episode assembly integration tests, including portrait 1080x1920 and 60 FPS output checks for tested assembly paths, plus optional soundtrack muxing. These tests do not establish real-time throughput across every pipeline stage.

### Verification status at this checkpoint

- The previous session reported successful CI for the relevant merged changes, but this log entry does not independently re-run CI.
- No claim is made here that every project issue is fixed or that the studio has passed full production acceptance.
- End-to-end production, visual QA, performance benchmarking, and regression review remain required before declaring the studio production-ready.

### Next planned work

1. Re-fetch current `main`, open PRs, and latest workflow runs; verify repository state rather than relying only on this historical checkpoint.
2. Inventory failing tests, TODOs, known defects, and high-risk production paths.
3. Execute/extend an end-to-end episode workflow covering script, scenes, character assets/animation, speech, lip sync, composition, render, mux, and final media inspection.
4. Validate final MP4 metadata with FFprobe (resolution, frame rate, codecs, duration, audio streams) and visually inspect representative frames.
5. Benchmark render throughput at target 1080x1920/60 FPS; report measured results separately from metadata correctness.
6. Fix findings in small isolated PRs; record exact commits, CI evidence, and limitations here and in `PROJECT_CONTEXT.md`.

## Entry template

For each subsequent work unit, append:

### YYYY-MM-DD — Short title

- **Goal:**
- **Finding/root cause:** (mark unconfirmed hypotheses as such)
- **Changes:** files and behavior changed.
- **Tests:** exact commands/suites and outcomes.
- **CI:** workflow/run URL or ID, tested commit SHA, result.
- **Decision:** merged, held, reverted, or follow-up required.
- **Remaining risks:**
- **Next step:**


### 2026-12-21 — Development log merged; README capability drift found and corrected

- **Goal:** Establish durable development history, then verify that the product overview accurately describes the current implemented speech and lip-sync paths.
- **Finding/root cause:** PR #86 added \`DEVELOPMENT_LOG.md\`. Both Python CI (run 50898035476) and the tests workflow (run 50898035409) completed successfully for head commit \`90e191041b73f285effe4423a1cb56db0c4e380e\`. PR #86 was squash-merged as \`7df87042cc03dc86bcd4f3487d1076bc913fec85\`. A subsequent README review found two stale overview bullets claiming episode audio was not mixed and audio-driven lip sync was not implemented, despite current episode-audio orchestration and dedicated lip-sync endpoints.
- **Changes:** Opened branch \`docs/sync-readme-production-capabilities\`. Updated the README overview to describe narration/dialogue/SFX mixing, advisory speech/audio QC, provider alignment, audio-reactive mouth analysis, and approximate six-shape viseme generation. Explicitly documented that the viseme mapping is heuristic and not language-aware phoneme recognition.
- **Tests:** Documentation-only change; no runtime tests run for this commit. Previous PR #86 CI success is recorded above and is not presented as validation of this new README change.
- **CI:** PR #86 head \`90e191041b73f285effe4423a1cb56db0c4e380e\`: Python CI run 50898035476 success; tests run 50898035409 success. Documentation branch commit: \`e8952b7fa7807ef38c1f366111ad2f780aebad0c\`.
- **Decision:** PR #86 merged. README correction prepared on a separate branch for review; not yet merged.
- **Remaining risks:** README sections elsewhere still describe stage-specific limitations; each must be checked against actual code before broad claims are changed. Approximate viseme timing is not phoneme-perfect and needs visual QA, particularly for Arabic. Full end-to-end production and throughput benchmarking remain open.
- **Next step:** Review README sections for other stale claims, inspect full-episode orchestration and endpoint contracts, then run a real end-to-end smoke test when provider credentials/services are available.


### 2026-12-21 — Full-episode output target mismatch identified and corrected

- **Goal:** Make the one-call full episode production endpoint accept the intended TikTok/Shorts portrait target and verify its requested frame rate in final QC.
- **Finding/root cause:** `FullEpisodeProductionRequest` constrained FPS to 12–30 and height to at most 1080, so the `/episodes/produce` orchestration could not request 1080x1920 at 60 FPS even though the lower-level shot-render and episode-assembly models allow up to 60 FPS and 1920px height. The orchestration also omitted `expected_fps` when calling final render QC, so it did not enforce the requested frame-rate target there.
- **Changes:** Updated `app/models/full_episode.py` to support FPS 12–60, dimensions 320–1920, and default to 1080x1920 at 60 FPS. Updated `app/services/full_episode.py` to pass `request.fps` into final `RenderQualityRequest.expected_fps`. Updated `tests/test_full_episode.py` so the full-pipeline test exercises portrait 1080x1920/60 FPS and asserts the final QC request checks the requested dimensions and frame rate.
- **Tests:** Not yet run in CI at the time of this entry. Test assertions are added; runtime performance is not benchmarked by this change.
- **CI:** Code branch commit at this checkpoint: `a9c525272c91a9e1be65077dcf370aa3a27716f5`.
- **Decision:** Prepared as a focused code PR; not yet merged.
- **Remaining risks:** This removes a request-schema/orchestration restriction and enables a 60 FPS target, but does not prove the entire animation pipeline can render in real time at 60 FPS. Individual shot render services, FFmpeg resource use, provider latency, visual quality, and end-to-end output still require integration testing and benchmarking.
- **Next step:** Run CI, review failures, then benchmark representative portrait episodes and inspect actual MP4 metadata and frames.



## Shot compositor static-asset preparation

- The shot compositor previously repeated background cover-resizing for every output frame and repeated character/face-overlay scaling (plus character facing flips) inside the frame loop, although those inputs are constant for a shot.
- Added a per-shot preparation step that computes the covered RGBA background, scaled/flipped character images and scaled face overlays once before FFmpeg frame delivery. Per-frame motion, rotation, face-cue activation, positioning, camera transforms and alpha compositing remain in the frame path.
- Kept the uncached `_compose_frame` call path intact for existing callers and added a prepared-assets path used by `render_composed_shot`.
- Added pixel-for-pixel regression coverage comparing cached and uncached frames across inactive/active face-cue times, character walk motion, facing flip and timed camera motion, plus prepared asset dimension checks.
- CI: PR #89 head `02f80a2dc6b0c64c37d345ddb25ed39b7301e10d` passed Python CI run `50904098170` and tests run `50904097823`; run `50904091772` also completed successfully. PR #89 was squash-merged into `main` as `e8bfb0b4428faa60b2224f1567ae22f9c3932c46`.
- Decision: merged after exact-head CI and patch review. No speedup or real-time 60 FPS claim is made; representative performance benchmarking remains outstanding.


### 2026-12-21 — Shot compositor static-asset preparation merged

- **Goal:** Avoid repeating shot-invariant image transforms for every rendered frame.
- **Changes:** Prepared background cover-resize, character scale/facing flip, and face-overlay scale once per shot; retained frame-dependent motion, rotation, cue activation, camera transforms and compositing. Added pixel-equivalence and prepared-dimension regression tests.
- **Tests:** Python CI run `50904098170` and tests workflow run `50904097823` passed on exact PR head `02f80a2dc6b0c64c37d345ddb25ed39b7301e10d`; run `50904091772` also completed successfully.
- **CI:** PR #89 squash-merged as `e8bfb0b4428faa60b2224f1567ae22f9c3932c46`.
- **Decision:** Merged.
- **Remaining risks:** No representative benchmark has measured the speedup or sustained 1080x1920/60 FPS throughput; visual QA and end-to-end validation remain open.
- **Next step:** Continue targeted audit of production render paths and add reproducible benchmark coverage.

### 2026-12-21 — Bound FFmpeg shot-render process lifetime

- **Finding:** `render_composed_shot` streamed raw frames to FFmpeg while keeping stderr on a pipe that was not drained until after all frames were written. A sufficiently large stderr stream could block FFmpeg and stall the producer; the process also had no execution timeout.
- **Change:** Redirect stderr to a temporary file during streaming, enforce a 1200-second process timeout, terminate and reap the child on timeout, and remove partial MP4 output.
- **Regression coverage:** Added a process-timeout test verifying termination, wait/reap behavior, and partial-output cleanup.
- **Validation:** All three GitHub Actions test checks passed on updated PR head `14f6213a92f0657e74bd25ca725560a1351346cb`.
- **Scope:** No frame composition or encoding settings changed; no performance claim is made.


### 2026-12-21 — Exercise shot-render watchdog during stdin delivery

- **Goal:** Directly cover the watchdog path that protects against FFmpeg stopping consumption while the producer writes raw frames to stdin.
- **Finding:** The existing timeout regression raised `TimeoutExpired` from `wait()`; it did not exercise the earlier frame-write phase where a blocked stdin can otherwise prevent reaching `wait()`.
- **Changes:** Added a deterministic fake-timer regression. The fake stdin write fires the watchdog callback, simulates the resulting broken pipe, and verifies process termination/reaping, watchdog cancellation, and removal of the partial MP4.
- **Tests:** Added focused coverage in `tests/test_shot_compositor.py`. CI validation is pending; no local or remote test pass is claimed yet.
- **Decision:** Opened as a separate test-only PR; production rendering code and encoding settings are unchanged.
- **Remaining risks:** The test deterministically exercises the watchdog callback during frame delivery but does not reproduce an OS-level blocked pipe or validate throughput.
- **CI:** All three GitHub Actions test checks passed on exact PR head `8e303b6f1843ce7ea01c2eb9ffc3cbe75c1b8807`.
- **Decision:** PR #92 was squash-merged as `5a5bce825cb8d6b4a9c731fc8535904adb973c28`.


### 2026-12-21 — Add reproducible shot-render benchmark harness

- **Goal:** Make the outstanding render-throughput measurement repeatable without external image, speech, or LLM services.
- **Finding/root cause:** Existing tests validate render correctness and output metadata, but do not measure the composed-shot renderer's wall-clock throughput at target portrait resolution.
- **Changes:** Added `scripts/benchmark_shot_render.py`. It creates synthetic local assets, invokes the real FFmpeg-backed `render_composed_shot` path, supports warm-up and repeated runs, and reports elapsed time, rendered FPS, real-time factor, output size, requested dimensions/FPS, Python/platform, and FFmpeg version. A lightweight default profile supports smoke checks; target profile is explicitly selected by CLI arguments.
- **Usage:** `python scripts/benchmark_shot_render.py` for the small smoke profile; `python scripts/benchmark_shot_render.py --width 1080 --height 1920 --fps 60 --duration 5 --warmup 1 --iterations 3` for a representative local measurement.
- **Tests:** CI will validate imports, lint and the existing test suite. The benchmark itself has not been run in a representative target environment; no throughput result or 60 FPS sustainability claim is made.
- **Decision:** Opened as a standalone benchmark-tooling PR; production rendering code and encoding settings are unchanged.
- **Remaining risks:** Results depend on CPU, FFmpeg build, OS and available resources. The synthetic scene is a controlled baseline and does not represent the full asset-generation/audio/episode pipeline.
- **Next step:** Validate the script in CI, then run target-profile measurements on the intended deployment hardware and record the environment and results.


### 2026-12-21 — Clean up partial shot outputs after failed episode rendering

- **Finding:** The full-episode orchestrator aborts before final assembly when one or more shot renders fail, but clips from earlier successful shots can remain in the render directory.
- **Changes:** On an incomplete shot-render result, the orchestrator now best-effort removes only returned files whose URLs use the owned `/media/renders/` route and whose resolved paths are direct MP4 children of the configured render directory.
- **Safety:** Cleanup is limited to the rendered-shot results from the current attempt; unrelated paths and files are not touched. Cleanup errors do not mask the original render failure.
- **Tests:** Added path-safety coverage for owned, unrelated, traversal-shaped and non-render URLs. A follow-up review also rejects symlink entries to prevent cleanup from following a link to an unrelated render file.
- **Scope:** This does not implement general retention/garbage collection or clean up generated assets/audio on later-stage failures.
- **Next step:** Review the exact patch and require all CI checks on the final PR head before merge.


### 2026-12-21 — Clean up episode output when subtitle sidecar publication fails

- **Finding:** FFmpeg assembly can complete successfully before the downloadable SRT sidecar is written. If SRT creation or writing then fails, the API raises but can leave an orphaned final MP4 and a partial subtitle file.
- **Changes:** The final sidecar write is now guarded; on failure, the renderer best-effort removes only the uniquely named MP4 and SRT paths created for that invocation, then re-raises the original exception.
- **Tests:** Added a regression test that simulates successful FFmpeg output followed by a partial SRT write failure and verifies both generated artifacts are cleaned up.
- **Scope:** Existing input shot clips, soundtrack assets, and outputs from other invocations are not targeted. FFmpeg timeout/non-zero exit cleanup remains unchanged.
- **Next step:** Run the full FFmpeg-backed CI suite and inspect the exact PR head before merge.


### 2026-12-21 — Clean final episode artifacts after quality-inspection failure

- **Finding:** The full-episode orchestrator assembled the final MP4 and SRT, then ran final render inspection. If inspection raised or returned failed checks, the request failed while both final deliverables could remain in storage.
- **Changes:** Final quality inspection is now guarded; on an exception or failed quality report, best-effort cleanup targets only the returned invocation-specific final MP4 and subtitle URLs under their respective media directories.
- **Safety:** Cleanup rejects non-matching routes, nested/traversal paths, wrong extensions and symlink entries. It does not remove shot clips, audio, generated assets or unrelated episode outputs; cleanup errors do not replace the quality failure.
- **Tests:** Added regression coverage for owned artifact deletion and rejection of traversal and symlink targets. CI validation is pending.
- **Next step:** Review the exact patch and require all checks on the final PR head before merge.


### 2026-12-21 — Clean partial audio generated during failed episode synthesis

- **Finding:** Parallel narration/dialogue and SFX tasks used fail-fast gathering. A provider failure could leave successfully published MP3 files from sibling tasks, and later episode-audio failures could leave voice/SFX files generated earlier in the same attempt.
- **Changes:** Parallel synthesis now collects task outcomes, removes successful sibling outputs on failure, and re-raises the original provider exception. Episode orchestration also cleans returned voice/SFX assets if a later synthesis or mixing/QC stage fails.
- **Safety:** Cleanup is limited to direct-child MP3 paths under the configured audio directory. URL-based cleanup accepts only `/media/audio/` filenames and rejects nested paths, traversal, wrong extensions and symlinks. Existing user tracks and unrelated media are not targeted; cleanup failures do not mask the primary exception.
- **Tests:** Added regressions for partial parallel speech and SFX failures and for voice cleanup when episode SFX generation fails. Full CI and exact-head review are required before merge.


### 2026-12-22 — Clean partial audio from failed lip-sync episode production

- **Finding:** The lip-sync episode orchestration generated narration/dialogue assets sequentially and then generated SFX and a mixed track without a failure cleanup boundary. A later synthesis, SFX, QC or mixing exception could leave audio files from the failed attempt.
- **Changes:** Added best-effort cleanup around the lip-sync orchestration using the existing invocation-owned audio URL validation and direct-child MP3 cleanup helper. The original exception is preserved.
- **Tests:** Added a regression test for narration/dialogue cleanup when the SFX stage fails, while preserving an unrelated user audio file. Exact-head CI is required before merge.


- **CI follow-up:** The first exact-head run exposed a test-isolation issue: the lip-sync orchestration resolves the module-level imported SFX function, so the regression test now patches that lookup directly. This keeps the test focused on the intended SFX failure path rather than invoking the real mixer.


### 2026-12-22 — Merge lip-sync partial-audio cleanup and audit architecture drift

- **Goal:** Close PR #98 only after exact-head CI, then compare the architecture document and frontend with the current backend.
- **Finding:** PR #98's exact head `5e3f9683b4358243b809c2aee570fdde74553502` passed Python CI run `51078827332` and tests run `51078827427`; both test jobs and their lint steps completed successfully. PR #98 was squash-merged and verified closed/merged as `9d2f7b15f047d1df6c9d708cfcc8b597247ff076`.
- **Architecture audit:** `docs/ARCHITECTURE.md` materially understated the current implementation: it described Piper narration and basic 2D rendering as the current milestone and listed audio mixing, SFX, lip sync and the React workspace as future work. Current routes/services include ComfyUI asset generation, background removal, layered character animation, shot composition/rendering, ElevenLabs narration/dialogue/SFX, aligned lip-sync, episode assembly and QC.
- **Frontend finding:** `frontend/src/App.tsx` is still a basic prompt/demo render screen. Project, asset and settings navigation are placeholders; it does not expose the full-episode workflow.
- **Changes:** Prepared a documentation-only reconciliation of `docs/ARCHITECTURE.md`, with implementation status and remaining work separated. Updated this log and `PROJECT_CONTEXT.md` to record the verified merge and audit findings.
- **Tests:** Documentation-only; no runtime behavior changed. CI for PR #98 validates its code/test changes, not this documentation branch.
- **Decision:** Architecture reconciliation opened separately for review; not yet merged.
- **Remaining risks:** The audit is based on the inspected routes, orchestration and README claims; provider availability, real end-to-end output quality, character identity consistency and full-pipeline throughput remain unproven.
- **Next step:** Review the documentation diff and run exact-head CI, then use the reconciled capability map to prioritize API contract and persistent project/job lifecycle work.


### 2026-12-23 — Roll back generated audio when downstream episode rendering fails

- **Finding:** Lip-sync audio orchestration cleaned generated voice, SFX and mixed MP3 files when audio synthesis/mixing itself failed, but returned only the mixed URL to the full-episode orchestrator. If shot rendering or final assembly failed after successful audio production, generated audio from that failed episode attempt remained on disk.
- **Changes:** The lip-sync audio result now carries an internal ownership manifest of generated voice, SFX and mixed audio URLs. The full-episode orchestrator uses the existing strict direct-child MP3 cleanup helper when a downstream shot-render, assembly or final-QC stage raises, and also removes partial shot MP4s returned by the failed render attempt.
- **Safety:** Cleanup is best-effort, restricted to generated audio URLs under `/media/audio/` and invocation-returned shot URLs under `/media/renders/`; unrelated user audio and render outputs are preserved. The original downstream exception is re-raised.
- **Tests:** Added regression coverage for a shot-render failure after successful audio generation, including voice/SFX/mix cleanup, partial-shot cleanup and preservation of an unrelated user track.
- **Validation:** Pending exact-head CI and patch review; no merge until all required checks pass.


### 2026-12-23 — Roll back visual assets after failed episode production

- **Finding:** Full-episode orchestration retained successfully generated character/location PNGs when another asset failed, and retained generated references/cutouts when cutout creation, visual/composition QC, audio production or downstream rendering failed.
- **Changes:** Added best-effort cleanup for invocation-returned /media/assets/ PNG URLs. The orchestrator tracks generated reference/preview URLs and each cutout/preview URL returned by background removal, then removes those owned files on failure across the remaining episode pipeline.
- **Safety:** Cleanup accepts only direct-child PNG filenames under the configured assets directory, rejects traversal, foreign URL prefixes and symlink entries, and never replaces the original production exception. Successful episode outputs remain available.
- **Tests:** Added regression coverage for partial asset-pack failure, visual QC failure after cutout creation, preservation of unrelated user images, traversal rejection and symlink preservation.
- **Validation:** Pending exact-head CI and patch review; no merge until all required checks pass.

- **Additional regression:** Extended the downstream shot-render failure test to assert cleanup of generated character/location references, previews and cutouts while preserving an unrelated user image.
- **Validation update:** This test-only follow-up is committed as `26489d7328690f267b7b1c92fc4794f41ed992f1`; exact-head CI remains unavailable/not yet reported.



### 2026-12-23 — Verify and document generated visual-asset cleanup

- **Merge:** PR #101 (`fix: clean visual assets after failed episode production`) was squash-merged as `b028881a06942c3b714884e898e9ea69d1d7209e`.
- **Exact-head validation:** Tests workflow run `51309232728` completed successfully on the final PR head.
- **Post-merge validation:** Tests run `51309460783` and Python CI run `51309461075` both completed with conclusion `success` on the merge commit.
- **Scope:** Invocation-owned generated PNG references, previews and background-removal cutouts are cleaned after relevant full-episode failures. Cleanup is best-effort, path-restricted and symlink-safe; unrelated user images and successful outputs are preserved.
- **Regression coverage:** Partial asset-pack failure, visual QC failure after cutout creation, downstream shot-render failure, traversal-shaped URLs and symlink preservation.
- **Decision:** Verified merged; stale pending-validation statements in `PROJECT_CONTEXT.md` are superseded by this checkpoint.
- **Remaining boundary:** This does not implement general media retention/garbage collection or prove full end-to-end production quality/performance.



### 2026-12-23 — Roll back aligned-viseme audio when cue construction fails

- **Finding:** Aligned speech audio was written directly to a final MP3 path before viseme-run smoothing and cue construction. An exception after the write but before return left an invocation-owned file whose URL had never reached the caller.
- **Changes:** Publish aligned speech through the existing atomic audio persistence helper, then guard all post-publication cue construction. If cue construction raises or the task is cancelled, remove only the exact generated MP3 filename through the existing restricted audio cleanup helper and re-raise the original exception.
- **Safety:** The generated filename is unique and the cleanup helper rejects paths outside the audio directory and symlink targets. Persistent viseme artwork is not touched.
- **Regression:** Simulate a failure during cue smoothing after the MP3 has been published; assert that the generated file is removed and an unrelated user MP3 remains unchanged.
- **Validation:** GitHub Actions tests run `51329622241` passed on commit `b388640bc1ed1df40470be5b9742fb483692b6da`; its test job completed `pytest -ra` and Python lint successfully. Re-run checks after this documentation checkpoint before merge.


### 2026-12-23 — Clean completed dialogue outputs on cancellation

- **Finding:** Parallel dialogue synthesis recovered generated paths from completed task results only. If the parent coroutine was cancelled, gather raised CancelledError and discarded those results, leaving MP3 files from tasks that had already completed.
- **Changes:** Each worker now registers its generated Path immediately after synthesis returns. The gather operation is guarded so cancellation and other propagated base exceptions clean invocation-owned paths before re-raising. Ordinary child failures use the same ownership registry.
- **Safety:** Cleanup continues to use the restricted direct-child MP3 helper; unrelated user audio is not included in the registry.
- **Regression:** A deterministic async test waits until one worker has published its MP3, cancels the parent while another worker is pending, and verifies the completed MP3 is removed while a pre-existing user MP3 remains.
- **Validation:** Pending exact-head CI and final patch review; do not merge until all required checks pass.


### 2026-12-23 — Clean completed episode image assets on cancellation

- **Finding:** Parallel episode asset generation used `asyncio.gather` with partial-result handling. If the parent coroutine was cancelled, completed worker results were discarded before the orchestration could collect their image and preview URLs, leaving attempt-owned PNGs behind.
- **Changes:** Each worker now registers its returned image and preview URLs immediately after generation. A propagated cancellation or other parent-level base exception cleans those registered URLs through the existing restricted direct-child PNG cleanup helper, then re-raises the original exception.
- **Safety:** Ordinary per-asset failures continue to support partial-result reporting; successful sibling assets are not deleted for a normal partial generation response. Cleanup is limited to URLs returned by completed workers and the configured assets directory.
- **Regression:** Cancel after one worker has published its image and preview while another worker remains pending; verify both generated files are removed and an unrelated pre-existing PNG is preserved.
- **Validation:** Pending exact-head CI and final patch review; do not merge until all required checks pass.


### 2026-12-23 — Scope ComfyUI cancellation to the submitted queued prompt

- **Goal:** Avoid leaving a cancellable pending ComfyUI prompt in the server queue when its local generation coroutine is cancelled.
- **Finding:** The adapter receives a ComfyUI `prompt_id` after submission but previously had no cancellation cleanup. The global `/interrupt` operation is unsafe for a shared server because it can interrupt work unrelated to this request.
- **Changes:** On task cancellation after a prompt ID is known, issue ComfyUI's queue-delete request with only that ID (`POST /queue`, `{"delete": [prompt_id]}`). Do not call the global interrupt endpoint. Shield the best-effort delete attempt and re-raise the original cancellation even if queue deletion fails.
- **Limitations:** Queue deletion only removes a prompt that remains pending; it cannot guarantee stopping a prompt already executing. If cancellation occurs while the submit request is in flight and before the response yields a prompt ID, this adapter cannot safely identify the submitted job for deletion. No remote cancellation guarantee is claimed.
- **Tests:** Added mocked asynchronous cancellation coverage for successful and failed queue-delete requests, asserting that only the exact prompt ID is targeted and global interrupt is never called.
- **CI:** Pending exact-head CI and review.


### 2026-12-23 — Remove partial episode text artifacts on write failure

- Finding: The episode renderer writes its temporary concat manifest and optional burn-in SRT before the FFmpeg cleanup block. A storage error during either write could leave a partially written, invocation-owned text file.
- Changes: Added a shared generated-text write helper that removes only its target path if writing raises, preserves the original exception, and is used for both SRT and concat-manifest creation.
- Safety: The helper does not touch shot inputs, audio inputs, completed outputs, or unrelated files. Existing FFmpeg timeout/failure cleanup remains unchanged.
- Regression: Simulate a partial write followed by an I/O error and verify the partial generated file is removed.
- Validation: Pending exact-head CI and patch review.


### 2026-12-23 — Clean prior temporary subtitle if concat-manifest write fails

- **Finding:** PR #107 safely removed a partially written concat manifest, but a preceding burn-in SRT from the same render attempt could remain if concat-manifest creation then failed.
- **Changes:** The concat-manifest write now removes the already-created invocation-owned burn-in SRT on any write failure, preserving the original exception.
- **Safety:** Cleanup is limited to the unique burn-in path and does not touch shot inputs or unrelated captions.
- **Regression:** Simulate a partial concat-manifest write after burn-in SRT creation; verify both temporary files are absent and the source shot remains intact.
- **Validation:** Pending exact-head CI and final patch review.


### 2026-12-23 — Clean partial final video when FFmpeg launch raises

- **Finding:** The renderer already removed partial MP4 output for timeout and non-zero FFmpeg exits, but an `OSError` raised while launching the process could bypass output cleanup.
- **Changes:** Added an `OSError` cleanup branch that removes only this invocation's unique final output path, then re-raises the original launch error. Temporary concat/subtitle cleanup remains in the existing `finally`.
- **Regression:** Simulate a failed FFmpeg launch after a partial output appears; assert the partial output and temporary concat manifest are removed while the source shot remains unchanged.
- **Validation:** Pending exact-head CI and patch review.


### 2026-12-23 — Clean completed SFX files when a batch is cancelled

- **Finding:** SFX batch generation cleaned completed files when a worker failed, but parent-task cancellation could discard `gather` results after one or more workers had already published audio files.
- **Changes:** Track each generated SFX path immediately after the worker returns from synthesis. On cancellation or another batch-level exception, clean only the paths registered by this invocation and re-raise the original exception.
- **Regression:** Cancel a two-cue batch after the first cue has completed while the second remains pending; verify the completed generated file is removed and an unrelated user audio file remains.
- **Validation:** Pending exact-head CI and patch review.


### 2026-12-24 — Close the ComfyUI prompt-submission cancellation race

- **Finding:** Cancellation after ComfyUI accepted `/prompt` but before the HTTP response exposed `prompt_id` left the caller unable to target the queued job for deletion.
- **Changes:** Submit each generation with a unique `client_id`. If cancellation occurs before a `prompt_id` is received, inspect only ComfyUI's pending queue and delete entries whose `extra_data.client_id` matches this invocation. If the prompt ID is known, retain direct ID-based deletion.
- **Safety:** Never call ComfyUI's global `/interrupt`; never delete queue entries belonging to another client. Cancellation cleanup uses a fresh HTTP client because the request client's async context has already exited. Running jobs may remain active because the global interrupt is unsafe for shared ComfyUI instances.
- **Regression:** Simulate cancellation while the `/prompt` response is pending, with both a matching and unrelated queue entry; verify only the matching prompt is deleted.
- **Validation:** Pending exact-head CI and patch review.


### 2026-12-24 — Reap FFmpeg on BaseException during shot composition

- **Finding:** The shot compositor cleaned up FFmpeg for ordinary exceptions and timeouts, but its process cleanup handler caught `Exception` only. `KeyboardInterrupt`, `SystemExit`, and cancellation-like `BaseException` paths could bypass process kill/reap and partial MP4 cleanup.
- **Changes:** Broaden the process cleanup handler to `BaseException`, kill a still-running FFmpeg process, wait for it to be reaped, remove only the attempt's output file, and re-raise the original exception (while retaining timeout translation).
- **Regression:** Inject `KeyboardInterrupt` during frame composition and assert FFmpeg is killed/reaped and the partial shot MP4 is removed.
- **Validation:** Pending exact-head CI and patch review.


### 2026-12-24 — Make final episode FFmpeg assembly asynchronous and cancellable

- **Finding:** The async full-episode orchestrator called synchronous `render_episode`, which used blocking `subprocess.run` for up to 1200 seconds. This blocked the event loop and delayed cancellation.
- **Changes:** Added `render_episode_async` using `asyncio.create_subprocess_exec` and bounded `communicate`; full-episode orchestration now awaits it. Cancellation and timeout kill and reap the child process, remove only the invocation's partial MP4, and retain cleanup of its concat/burn-in manifests.
- **Compatibility:** Kept the synchronous `render_episode` entry point as a wrapper for existing synchronous callers and tests.
- **Regression:** Verify the event loop remains responsive during final assembly, cancellation kills/reaps the child, partial output and concat manifest are removed, and the source shot remains intact. Existing timeout/failure/output tests now mock the async process interface.
- **Validation:** Pending exact-head CI and patch review.


### 2026-12-24 — Await episode asset workers before cancellation cleanup

- **Finding:** Episode asset generation used `asyncio.gather(..., return_exceptions=True)`. When the parent task is cancelled, gather propagates cancellation to children but the orchestration must not assume every child's cancellation handler and output registration has completed before local file cleanup begins.
- **Changes:** Create explicit worker tasks; on parent cancellation/failure, cancel unfinished workers, await all workers with `return_exceptions=True`, then clean the complete list of attempt-owned output URLs.
- **Regression:** Add a deterministic race test where a worker finishes cancellation handling by returning/registering late outputs; assert parent cancellation waits and removes both earlier and late outputs.
- **Ownership:** Cleanup continues to use the existing attempt-owned generated URL list and media-storage path validation; unrelated user files remain outside the list.
- **Validation:** Pending exact-head CI and patch review.


### 2026-12-24 — Remove timed-out ComfyUI prompts from the pending queue

- **Finding:** Explicit task cancellation attempted to delete this request's queued ComfyUI prompt, but the generation timeout path raised without attempting the same targeted cleanup.
- **Changes:** On generation timeout, best-effort delete only the known prompt ID from ComfyUI's pending queue. Cleanup errors do not replace the original timeout error; the global `/interrupt` endpoint is not used.
- **Regression:** Verify exact prompt-ID deletion and absence of global interruption.
- **Scope:** Removes a prompt only if it remains pending; does not claim to stop a job already executing remotely.
- **Validation:** Pending exact-head CI and patch review.


### 2026-12-26 — Merge ComfyUI timeout cleanup and establish durable production-recovery design checkpoint

- **Goal:** Close the reviewed ComfyUI timeout queue-cleanup change, verify the post-merge mainline, and resume the previously agreed design work for durable episode-production state and restart recovery.
- **Merge:** PR #116 was squash-merged into `main` as `d41a00ac407bf8a6038ff185e67c9221b3d62aa8` at 2026-12-26 13:38:15 UTC. The change removes only this request's known prompt from ComfyUI's pending queue after timeout; it does not use global `/interrupt` and cannot stop work already executing remotely.
- **CI:** Post-merge Python CI run [51955543888](https://github.com/mouatez02/Ai-Animation-studio/actions/runs/51955543888) and Tests run [51955543837](https://github.com/mouatez02/Ai-Animation-studio/actions/runs/51955543837) both completed successfully on merge commit `d41a00ac407bf8a6038ff185e67c9221b3d62aa8`.
- **Architecture finding:** `produce_episode` currently runs as one in-process sequence. It returns a result only after all stages complete, and has no durable production ID, persisted stage state, attempt/lease ownership, checkpoint manifest or restart recovery path. Re-invoking `POST /episodes/produce` reruns the sequence; it is not resume.
- **Existing foundations:** The pipeline already has stage-specific preflight/QC, async cancellation for selected operations, and invocation-scoped cleanup for generated images/audio/shots/final outputs. These protections should be retained and reused; they are not a durable job lifecycle.
- **Dependency finding:** The project currently has FastAPI/Pydantic and media dependencies but no database/ORM dependency or persistent project/job repository. `Settings` currently exposes a media directory but no database configuration. The full-episode request is a single Pydantic payload, and the API route directly awaits `produce_episode`.
- **Design decision:** Do not add a superficial status field or simply rerun `produce_episode`. First define a persistent production record and stage-attempt/checkpoint model with explicit states (`pending`, `running`, `completed`, `failed`, `cancelled`), stable production identity, serialized request/config snapshot, stage outputs/ownership manifest, timestamps, error metadata, and exclusive worker lease/claim semantics. Recovery must validate the previous stage's output files before reusing them and resume only from the first incomplete/invalid stage. A uniqueness/lease rule must prevent two workers from running the same production concurrently.
- **Storage decision pending:** Select and document the minimal durable storage backend and migration strategy before implementation. The current repository does not establish a database choice; do not silently assume in-memory state or introduce a broad distributed queue.
- **Tests required before integration:** Persistence across repository/process re-instantiation; valid completed-stage reuse; missing/corrupt output invalidation; failed-stage retry without rerunning valid earlier stages; cancelled-stage behavior; stale-running lease recovery; and concurrent-claim exclusion. Use temporary isolated storage in tests.
- **Next step:** Implement the persistence schema/repository and deterministic recovery planner as an isolated layer, with focused tests. Only after that passes should the lifecycle be connected to `/episodes/produce` and exposed through status/retry endpoints.


### 2026-12-26 — Add isolated SQLite production-state repository

- **Goal:** Begin the durable production/recovery milestone without changing the existing one-call episode pipeline or API behavior.
- **Changes:** Added `app/services/production_state.py`, a standard-library SQLite repository with durable production request snapshots and SHA-256 fingerprints; production states (`pending`, `running`, `completed`, `failed`, `cancelled`); per-stage attempt history and output/error checkpoints; atomic `BEGIN IMMEDIATE` worker claims; expiring leases and lease-owner fencing; lease renewal; stage start/completion/failure; explicit finish and cancellation.
- **Recovery safety:** Reclaiming an expired running lease marks any abandoned running stage attempt as failed before a new attempt can begin. Completed stage attempts are immutable through the current API. The repository does not yet decide whether output files are reusable; artifact existence/integrity validation and a deterministic resume planner remain a separate required layer.
- **Tests added:** `tests/test_production_state.py` covers persistence across store recreation, exclusive claims, stale-worker fencing, lease-expiry recovery, retry attempt history, finish guards, cancellation, missing records and JSON serialization validation.
- **Integration boundary:** No endpoint or `produce_episode` orchestration has been changed. The new repository is intentionally isolated until its behavior is validated and a recovery planner is designed.
- **Validation:** GitHub Actions exact-PR-head CI is pending. Do not merge until Python CI and Tests both pass on the final head.
- **Remaining risks:** SQLite is appropriate for a single-host deployment and local durable state; multi-host workers sharing a network filesystem are not supported by this design. A production deployment must choose a persistent local volume and configure the database path. Stage outputs currently store JSON metadata only; they are not proof that referenced media files still exist or are intact.
- **Next step:** Validate exact-head CI, review transaction/lease edge cases, then add a pure recovery planner that reuses only completed checkpoints whose required artifacts pass path-safe existence/integrity validation.


- **CI correction:** The first exact-head test run exposed two test/repository-shape issues (nullable `error_json` was left in the returned stage-attempt dictionary; the invalid-input test incorrectly expected SQLite initialization files not to exist). Fixed the decoder to consume nullable fields consistently and changed the test to assert that no production record was persisted. The initial run had 420 passed and 2 failed; the corrected head requires a fresh full CI run. No merge until the corrected exact head passes.


- **Additional review fix:** A follow-up inspection found the same nullable-column normalization pattern in the production-record decoder. Updated it to remove internal `error_json`/`result_json` storage fields even when NULL, and extended the persistence test to assert the public record exposes only decoded `error`/`result` values. Fresh exact-head CI is required.


### 2026-12-26 — Merge durable SQLite state store and add checkpoint recovery planner

- **Previous milestone merge:** PR #118 was squash-merged as `c47ada6146616b19e95a87528f64505be963b898`. Exact PR-head Python CI run `51956354867` and Tests runs `51956354956` / `51956352236` passed on `121ccf09bf148846690f8c3f564b8b9c65b138d4`. Post-merge Python CI and Tests both passed on the merge commit.
- **Goal:** Define the safe reuse boundary for persisted stage checkpoints before connecting recovery to media production.
- **Changes:** Added `app/services/production_recovery.py`. It validates each declared artifact using a media-root-relative path, rejects absolute/traversal/backslash/symlink paths, checks regular-file existence, exact byte size and SHA-256, and returns a deterministic recovery plan that reuses only the valid completed prefix. The first missing, failed, incomplete or corrupt stage and every downstream stage are invalidated.
- **Tests added:** `tests/test_production_recovery.py` covers valid artifacts, unsafe/missing paths, malformed manifests, symlinks, modified files, JSON-only checkpoints, valid completed prefixes, first-invalid-stage stopping, retry selection and invalid stage order.
- **Integration boundary:** The planner is isolated and is not yet called by `produce_episode` or any API route. Existing production remains unchanged. Stage outputs must adopt the documented `artifacts` manifest shape before file-backed checkpoints can be reused.
- **Validation:** New PR exact-head CI is pending. No pass is claimed for this planner until both Python CI and Tests pass on the final PR head.
- **Remaining risks:** SHA-256 verification adds I/O proportional to artifact size; future orchestration may need a deliberate verification policy for very large outputs, but must not silently trust a stale path. The planner cannot guarantee external provider jobs have stopped, and it does not itself perform cleanup or restart a worker.
- **Next step:** Pass CI and review planner edge cases; then define stage names/output manifests for the actual episode pipeline and integrate persistence/recovery behind explicit production IDs without changing the existing endpoint's behavior until the new path is covered end-to-end.


### 2026-12-26 — Close SQLite repository connections deterministically

- **Previous milestone merge:** PR #119 was squash-merged as `c6ff923492134bce0ff54c49ec1ef76986233f6c`. Exact-head Python CI run `51956696560` and Tests run `51956696573` passed on `50e5dd1178e9b5d2d5a17d533fac755df6029f77`.
- **Finding:** The SQLite connection context manager commits/rolls back but does not close the connection. The initial repository used `with self._connect()`, which could retain SQLite handles across repeated store operations.
- **Changes:** Added a repository-owned `_connection()` context manager that commits successful open transactions, rolls back on any `BaseException`, and always closes the handle. Replaced all 11 direct connection context usages.
- **Regression:** Added a test that captures a repository connection and confirms it is closed after a read operation.
- **Validation:** Exact-head CI pending. No merge until Python CI and Tests both pass.
- **Next step:** Pass exact-head CI, then continue with explicit production stage contracts and checkpoint integration design.


- **CI correction:** The first exact-head run exposed that the initial replacement had changed only schema initialization while ten repository methods still used the raw connection context. The connection-closure regression correctly caught this. Replaced all remaining ten call sites with `_connection()`; the corrected exact-head CI must pass before merge.


### 2026-12-26 — Add background heartbeat for long-running production leases

- **Verified baseline:** PR #120 merged as `4b37a2568849b42c4d48c16324a647c9ae75de56`; both post-merge workflows (Python CI and Tests) completed successfully on that exact main commit.
- **Pipeline inspection:** `produce_episode` currently runs a linear sequence of planning, preflight checks, asset generation, cutout/QC, audio, synchronous shot rendering, final assembly and final QC. The durable state store and recovery planner are not yet connected to this function or the `/episodes/produce` route.
- **Risk identified:** Production stages can run longer than the store's default 60-second lease. A heartbeat running only on the asyncio event loop is insufficient because shot rendering is synchronous and can block that loop.
- **Change:** Added `ProductionLeaseHeartbeat`, which renews a worker lease from a dedicated daemon thread, records renewal failures, exposes a fail-closed `assert_alive()` check for stage boundaries, and stops/join its thread on context exit.
- **Tests:** Added coverage for background renewal, renewal rejection, clean shutdown, invalid configuration and repeated startup.
- **Integration boundary:** This helper is not yet called by `produce_episode`. The orchestration integration must claim the job, start the heartbeat, call `assert_alive()` between stages, and preserve the existing endpoint response/cleanup semantics. A blocking provider call may continue until it returns, but lease-fenced persistence must reject stale writes.
- **Validation:** New PR exact-head Python CI and Tests are pending; do not merge before both pass.
- **Next:** Integrate a durable production execution entry point with explicit production IDs, heartbeat ownership, stage checkpoints and validated artifact reuse. Keep the legacy endpoint behavior unchanged until end-to-end restart tests cover the new path.


- **CI finding and correction:** Initial exact-head CI reported 3 failures (444 passed): `assert_alive()` incorrectly treated the worker thread's normal stop during context exit as lease loss, and the rejection test asserted the failure inside the context but did not expect the same fail-closed error to propagate from context exit. Updated the lifecycle check to distinguish "never started" from "stopped after start", and corrected the test to assert the propagated context-exit error. A fresh exact-head run is required; no pass is claimed yet.


### 2026-12-26 — Merge threaded production lease heartbeat

- **Merge:** PR #121 squash-merged as `3319437215f17e5a383c4954e41ba7b007b7abd3`.
- **Exact-head validation:** Python CI run `51957611439` and Tests runs `51957611472` / `51957609717` passed on final PR head `89c05147c9b84ab536e3f33e263448336e089410`.
- **CI correction:** The first run had 3 failures (444 passed), caused by treating normal thread shutdown as lease loss and by a test not expecting the fail-closed context-exit error. Both were corrected; all exact-final-head workflows passed.
- **Result:** Main now includes a dedicated-thread lease heartbeat. It renews a lease independently of the asyncio event loop, reports renewal rejection through `assert_alive()`, and stops the thread on context exit.
- **Limitation:** The helper is not yet integrated into `produce_episode` or the API. It is a prerequisite, not a claim that production can already resume.
- **Next:** Add a durable execution runtime that owns the production ID, exclusive claim, heartbeat, per-stage attempt transitions, checkpoint validation, and final completion/failure. Integrate it behind a separate opt-in endpoint first; retain the legacy endpoint until restart tests prove compatibility.


### 2026-12-26 — Merge threaded production lease heartbeat

- **Merge:** PR #121 squash-merged as `3319437215f17e5a383c4954e41ba7b007b7abd3`.
- **Exact-head validation:** Python CI run `51957611439` and Tests runs `51957611472` / `51957609717` passed on final PR head `89c05147c9b84ab536e3f33e263448336e089410`.
- **CI correction:** The first run had 3 failures (444 passed), caused by treating normal thread shutdown as lease loss and by a test not expecting the fail-closed context-exit error. Both were corrected; all exact-final-head workflows passed.
- **Result:** Main now includes a dedicated-thread lease heartbeat. It renews a lease independently of the asyncio event loop, reports renewal rejection through `assert_alive()`, and stops the thread on context exit.
- **Limitation:** The helper is not yet integrated into `produce_episode` or the API. It is a prerequisite, not a claim that production can already resume.
- **Next:** Add a durable execution runtime that owns the production ID, exclusive claim, heartbeat, per-stage attempt transitions, checkpoint validation, and final completion/failure. Integrate it behind a separate opt-in endpoint first; retain the legacy endpoint until restart tests prove compatibility.


### 2026-12-26 — Define versioned episode stage checkpoint contracts

- **Verified baseline:** PR #121 merged as `3319437215f17e5a383c4954e41ba7b007b7abd3`; final PR-head Python CI and Tests passed.
- **Change:** Added `production_stage_contracts.py` with a stable ordered stage registry matching the current `produce_episode` flow: planning, plan preflight, visual asset generation, visual asset preflight, audio generation, shot rendering, final assembly, and final quality control.
- **Checkpoint format:** Versioned JSON payload plus a media artifact manifest. Local `/media/...` URLs are converted to safe media-root-relative paths and recorded with exact byte size and SHA-256. Pydantic models are serialized using JSON mode.
- **Reuse validation:** Checkpoint reads verify schema version, stage identity, payload shape, and all artifact hashes through the existing recovery validator. Unsafe paths, query/fragment URLs, symlinks, missing files, and tampered artifacts are rejected.
- **Tests:** Added coverage for registry uniqueness/order, Pydantic serialization, JSON-only stages, path safety, symlinks/missing files, schema/stage mismatch, tampering and unsupported payload values.
- **Integration boundary:** These contracts are not yet wired into `produce_episode`. The registry and output shape are the prerequisite for a later stage-by-stage durable executor; legacy production remains unchanged.
- **Validation:** Exact-head Python CI and Tests pending. Do not merge until both pass.
- **Next:** Build the opt-in durable executor using this registry, SQLite store, heartbeat and recovery planner; only then connect it to a separate API route and add end-to-end interruption/restart tests.


### 2026-12-26 — Merge versioned episode stage checkpoint contracts

- **Merge:** PR #122 squash-merged as `30b929b17a1561d477f2a1e71ff1168e7dad8838`.
- **Exact-head validation:** Python CI run `51957875865` and Tests run `51957875886` passed on final PR head `dd6128817e94f5e19c38ea481d86714dd2b9e83d`.
- **Change:** Added an ordered eight-stage registry matching the current production pipeline and versioned checkpoint creation/read helpers.
- **Integrity:** Checkpoints serialize Pydantic outputs to JSON and hash all embedded local media outputs (relative path, exact size, SHA-256). Reads reject unsafe paths, symlinks, missing/tampered artifacts, wrong stage IDs and unsupported schema versions.
- **Scope:** The contracts remain isolated and are not yet called from `produce_episode`. The SQLite state store, recovery planner, heartbeat and stage contracts now exist as separate tested building blocks; end-to-end durable execution is still pending.
- **Next:** Implement the durable execution coordinator that claims a production, owns its heartbeat, executes/records each stage, restores validated checkpoint payloads, and persists final state. Then expose it through a separate opt-in API route and test worker interruption/restart before considering replacement of the legacy endpoint.


### 2026-12-26 — Add durable stage execution coordinator (PR pending)

- **Verified baseline:** PR #122 merged as `30b929b17a1561d477f2a1e71ff1168e7dad8838`; its final PR-head Python CI and Tests passed.
- **Change:** Added `DurableProductionExecutor`, a generic async coordinator that validates the complete eight-stage handler registry before claiming work, claims exclusive SQLite worker ownership, starts the dedicated-thread lease heartbeat, builds a recovery plan, and reuses only validated completed checkpoints.
- **Execution semantics:** Each missing stage is recorded as a new attempt, can run a synchronous or asynchronous handler, is checked against lease ownership before checkpointing, and persists a versioned artifact manifest before the next stage begins. Failures are recorded only while the worker still owns a live lease.
- **Recovery behavior:** A failed production can be claimed by a replacement worker; earlier completed checkpoints are restored while the failed stage and downstream stages are rerun.
- **Terminal transition:** The heartbeat is stopped before the final `finish()` transition, because finishing clears the lease and a post-finish renewal would be incorrectly interpreted as lease loss.
- **Tests:** Added success path, interrupted-stage resume/no-repeat, async handlers, and invalid registry tests.
- **Scope boundary:** The coordinator is not yet wired to concrete `produce_episode` stage adapters or exposed through an API endpoint. It is a tested orchestration primitive, not yet end-to-end episode restart.
- **Validation:** Exact-head Python CI and Tests pending. Do not merge until both pass.
- **Next:** Validate this coordinator in CI, then add typed request/status endpoints and concrete stage adapters behind an opt-in durable route. Preserve the legacy route until provider interruption and real media artifact restart tests pass.


- **CI finding and correction:** The first full pytest run reported 1 failure with 462 passed. The failure was in the new resume test's assertion range: it incorrectly expected the stage immediately before the failed audio stage to be rerun. The executor behavior was correct; corrected the test to assert that all four prior successful stages are reused, the failed audio stage runs again, and later stages run once. Fresh exact-head CI is pending.


### 2026-12-26 — Merge durable stage execution coordinator

- **Merge:** PR #123 squash-merged as `199b3895bb24b346b531a159b651f4d9cda4786b`.
- **Exact-head validation:** Python CI run `51958548910` and Tests run `51958548904` passed on final PR head `f4294114cb1a3e2aa9267c9ef1c37d9be16772df`.
- **CI correction:** The first run exposed one incorrect assertion in the resume test (462 passed). The test had accidentally included the last already-completed stage in the rerun set. Corrected the assertion; the final exact-head CI passed.
- **Change:** Main now includes `DurableProductionExecutor`, which claims an exclusive worker lease, runs a dedicated-thread heartbeat, plans recovery, restores only verified completed checkpoints, executes sync/async stage handlers, records each stage attempt, and persists final state.
- **Tested behavior:** Full eight-stage success; simulated interruption at audio followed by replacement-worker resume without rerunning the four earlier successful stages; async handlers; invalid handler registry rejected before claiming.
- **Scope:** This remains a generic coordinator. It is not yet wired to concrete episode-generation stage adapters or an API endpoint. The legacy `/episodes/produce` route remains unchanged, so real provider-driven episode restart is not yet complete.
- **Post-merge CI:** Python CI run `51958678801` and Tests run `51958678892` have started on merge commit `199b3895bb24b346b531a159b651f4d9cda4786b`; awaiting completion.
- **Next:** Add an opt-in durable production API and status endpoint, then build concrete stage adapters incrementally. Preserve the legacy endpoint until end-to-end tests cover interruption during real provider calls, artifact validation, stale-worker fencing and final assembly recovery.


- **Post-merge validation completed:** Python CI run `51958710380` and Tests run `51958710377` passed on current main commit `111277e98d30e4bbb1f4f4c5676529159b263e80`. No post-merge failure remains for PR #123.


### 2026-12-26 — Connect concrete episode services to durable stage contracts (PR pending)

- **Verified baseline:** PR #123 is merged; Python CI and Tests passed on main commit `111277e98d30e4bbb1f4f4c5676529159b263e80`.
- **Change:** Added `build_episode_stage_handlers()` to map the real production services into the eight durable stage names: planning, plan/audio/speech preflight, ComfyUI asset generation, character cutouts and visual/composition QC, speech/audio generation, shot rendering, final FFmpeg assembly, and final render QC.
- **Resume boundary:** Each handler consumes prior-stage JSON payloads and reconstructs typed Pydantic models where required. The request is captured as immutable job input. Existing `produce_episode` and `/episodes/produce` are untouched.
- **Artifact integrity:** Persisted stage outputs expose local media URLs for generated assets, cutouts, audio, rendered shots and final output so the existing checkpoint manifest can hash them before reuse.
- **Tests:** Added an import/registry contract test confirming the real adapter factory returns all eight handlers in the exact durable stage order.
- **Known limitation:** This is the concrete adapter layer only. It is not yet exposed through an API or exercised end-to-end against mocked providers and a simulated restart. Partial files created inside a failed provider stage may require later orphan cleanup.
- **Validation:** Exact-head Python CI and Tests pending. Do not merge until both pass.
- **Next:** Add a separately named opt-in durable create/status API with a persistent state DB and a bounded background execution strategy, then add endpoint and stage-boundary recovery tests. Do not replace the legacy endpoint.


- **CI correction:** The exact-head run on `2e483c5238a1e148846ffcffbbbaf7fea64a2a34` passed Python CI and Tests. A subsequent defensive-path review found one diagnostic-only reference using dictionary indexing on the typed EpisodePlan in the incomplete-shot error branch; corrected it on the PR branch. Fresh CI for the updated head is pending; do not merge until it passes.


### 2026-12-26 — Merge concrete episode stage adapters

- **Merge:** PR #124 squash-merged as `049f503f33c38838a555de4c81a2f626e2e2db49`.
- **Exact-head validation:** Python CI run `51960174259` and Tests run `51960174296` passed on final PR head `8663d3c86a0c5f6442d76778173d94e8c06f668c`.
- **Change:** Added concrete adapters from the current episode services to all eight durable stages: planning, preflight, ComfyUI asset generation, cutouts/visual QC, audio, shot rendering, final assembly, and final QC.
- **Artifact coverage:** Generated visual assets, cutouts, audio, shot renders and final media URLs are retained in stage outputs so checkpoint creation records SHA-256 manifests and validates files before reuse.
- **Correction during review:** Fixed a typed EpisodePlan diagnostic branch before merge; final exact-head CI passed.
- **Scope:** This adapter factory is merged, but no API route or background worker invokes it yet. End-to-end provider restart and real media recovery are still unproven. The legacy `/episodes/produce` route remains unchanged.
- **Next:** Implement an opt-in durable job API and process-lifecycle-safe worker strategy, including startup recovery of pending/expired jobs, status polling, and concurrency limits. Add endpoint tests and a simulated process restart before enabling it for production.


- **Post-merge validation completed:** Python CI run `51960360963` and Tests run `51960360909` passed on main commit `19155240f1f15ab422ad2aea5239701435990d7a`.


### 2026-12-26 — Add opt-in durable episode job API (PR pending)

- **Change:** Added `POST /api/v1/episodes/production-jobs` to persist a validated full-episode request and enqueue its durable execution through FastAPI BackgroundTasks.
- **Status:** Added `GET /api/v1/episodes/production-jobs/{id}` with job state, current stage, errors/results and per-stage attempt history.
- **Recovery:** Added explicit `POST /api/v1/episodes/production-jobs/{id}/resume`; it rejects completed/cancelled jobs and active leases, and allows retry after failure or lease expiry. Checkpoint recovery is delegated to the durable executor.
- **Persistence:** Added configurable `PRODUCTION_STATE_DB` setting, defaulting to `media/production_state.sqlite3`.
- **Compatibility:** Legacy `POST /api/v1/episodes/produce` is unchanged. Durable job API is opt-in.
- **Correctness review:** Normalized Pydantic outputs to JSON-compatible dictionaries between stages; this avoids downstream stages indexing model instances as dictionaries during a live run and makes same-run payloads match restart payloads.
- **Tests:** Added API tests for persisted create/status behavior and refusal to resume while a live worker lease exists.
- **Operational limitation:** FastAPI BackgroundTasks are process-local, not a dedicated durable queue. If the server process exits mid-job, SQLite checkpoints remain and the explicit resume endpoint can restart after lease expiry, but automatic startup scanning/requeue and multi-process scheduling are not implemented. Do not claim automatic crash recovery.
- **Validation:** Exact-head Python CI and Tests pending. Do not merge until both pass.
- **Next:** Validate CI, then implement startup recovery/scheduling only after defining deployment worker ownership and single-host/multi-process constraints.


### 2026-12-26 — Merge opt-in durable episode job API

- **Merge:** PR #125 squash-merged as `89b60c4fec9a582351ff33268c1a83dacc735afc`.
- **Exact-head validation:** Python CI run `51960825999` and Tests run `51960825986` both passed on PR head `6d8d8b542eee174205f0aad0b39450c24d671fa9`.
- **API:** Added durable job create/status/resume endpoints and configurable SQLite state database.
- **Execution:** Persisted request is reconstructed into the real eight-stage adapter registry and executed through the durable executor. Stage output payloads are normalized to JSON-safe dictionaries so live and resumed execution share the same shapes.
- **Compatibility:** Legacy `/episodes/produce` remains unchanged; durable jobs are opt-in.
- **Operational boundary:** FastAPI BackgroundTasks are process-local. SQLite checkpoints survive process exit, but automatic startup requeue and a dedicated multi-process worker are not implemented. Explicit resume is required after lease expiry. Do not claim automatic crash recovery or production-grade distributed queue semantics.
- **Post-merge CI:** Python CI run `51960992685` on merge commit `89b60c4fec9a582351ff33268c1a83dacc735afc` is queued; awaiting result.
- **Next:** Implement single-owner worker lifecycle and startup recovery for the deployment model, plus integration tests that terminate/restart the worker between real stage boundaries. Add bounded concurrency and idempotent job dispatch before production rollout.


## Latest verified milestone — PR #126 merged

- Added `app/services/production_worker.py`, a separately launched polling worker (`python -m app.services.production_worker`) with graceful SIGINT/SIGTERM shutdown and configurable per-process concurrency via `PRODUCTION_WORKER_CONCURRENCY`.
- The worker discovers pending jobs and expired running leases from SQLite. The existing executor remains the atomic lease claimant, so competing worker processes may see the same candidate but only one can own its live lease.
- Durable job creation no longer schedules process-local FastAPI BackgroundTasks. The API persists requests; the worker polls independently. Explicit resume requeues failed jobs; expired running jobs remain running until the next atomic claim marks abandoned stage attempts failed. Failed jobs are not retried automatically.
- Added store methods for runnable-job discovery and explicit requeue, plus worker/API tests for discovery, active lease protection, explicit retry, and local concurrency bounds.
- The legacy `/episodes/produce` endpoint is unchanged.
- Operational boundary: concurrency is bounded per worker process, not globally. Run one dedicated worker process for a single-host deployment; multiple processes can safely contend for claims through SQLite, but aggregate concurrency is the sum of their configured limits. This does not establish multi-host guarantees; use a reliable shared local filesystem/database topology and do not place SQLite WAL on an unsupported network filesystem.
- Startup recovery is polling-based: pending jobs and expired leases are discovered after worker start. A hard kill may leave an in-flight provider operation running until its process exits and its lease expires; provider-side effects are not exactly-once. Completed, verified stage checkpoints are reused by the executor.
- PR #126 merged as `93d4238a45c489217a011f6c00ab8dc0f0c216bc`; exact PR head `4e896a65feae8461725f76583993d016f68dc609` passed Python CI run `52087089998` and Tests run `52087089991`. Post-merge Python CI run `52087210920` and Tests run `52087210972` both passed on the merge commit.
- This validates unit/integration test coverage and code quality, not a live deployment or real external-provider interruption test.


## Latest verified milestone — PR #127 process-boundary recovery test merged

- Added a subprocess integration test that executes the durable coordinator in one Python process, simulates a failure at the audio stage, lets that process exit, and opens the same SQLite state in a fresh Python process.
- The second process resumes from the persisted stage checkpoints; the test asserts that the four successful stages are not invoked again, the failed audio stage is retried, downstream stages execute once, and the production reaches completed.
- This validates SQLite/coordinator recovery across Python process boundaries with deterministic stage handlers. It does not yet simulate a real OS SIGKILL of the dedicated polling worker while an external provider request is in flight, nor does it validate real provider idempotency.
- PR #127 merged as `d70d857fa0692b454845bed8d2873daedcca08fb`; exact PR head `c2442b61af0f8e68be99332cdac332e330f0ca95` passed Python CI run `52087761578` and Tests runs `52087761594` / `52087755212`. Post-merge Python CI run `52087895952` and Tests run `52087895971` both passed on the merge commit.


## Worker discovery and failure observability hardening — 2026-12-27

- Follow-up review found bounded-query starvation: locally active IDs could occupy the worker's candidate window and delay later pending jobs.
- The worker now excludes its active IDs directly in the SQLite candidate query. Exclusions use bound SQL placeholders; atomic lease claims remain the cross-process ownership authority.
- Worker task completion now clears local bookkeeping and logs uncaught task exceptions.
- Regression tests cover active-ID exclusion and later-job discovery. Exact-head CI is pending; no merge or provider-level execution claim is made.


## Cross-process worker lease verification — 2026-12-27

- Added a multiprocessing regression test in which two independent Python processes race to claim the same pending production against one SQLite database; exactly one may acquire the lease.
- Added a lease-fencing test proving an expired worker cannot complete its stale stage attempt after a replacement worker claims the production.
- These tests exercise SQLite ownership and stale-writer rejection with deterministic local state; they do not invoke external media providers or establish exactly-once provider side effects.
- Exact-head CI is pending.


- PR #129 merged as `b619c2f638e4478e141bc2468fdda61f181a75ce`; exact-head Python CI run `52088992045` and Tests run `52088992051` passed. Both post-merge checks passed on the merge commit.


## Worker shutdown and lease-renewal hardening — 2026-12-27

- The polling worker now refuses new dispatch once its stop event is set, including direct run_once() calls after shutdown begins.
- Added lifecycle tests proving active work is drained before serve() returns, queued work remains pending, and a pre-stopped worker performs no initial dispatch.
- Added an executor regression test with a synchronous stage longer than the configured lease; a competing claimant remains fenced while the dedicated heartbeat thread renews ownership.
- These are deterministic local tests. They do not send OS SIGTERM/SIGINT to a live worker subprocess, test real media providers, or guarantee exactly-once external side effects. Exact-head CI is pending.


- PR #130 merged as 2168b0b26c68461290a2199dbd91103828981b76. Exact-head Python CI run 52089715832 and Tests run 52089715919 passed; post-merge Python CI run 52089849185 and Tests run 52089849191 also passed on the merge commit.
- The worker now declines dispatch after stop is requested, and regression tests cover draining active work, leaving queued work pending, and heartbeat renewal across a synchronous stage longer than the lease. OS-level signal delivery to a live worker subprocess remains untested.

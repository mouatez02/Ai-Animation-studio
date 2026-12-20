# AI Animation Agent

An agent-first system for turning an episode brief or script into a fully produced animated episode. The intended product is an autonomous creative production agent—not a manual animation editor.

## Product direction

The user provides a story, script or episode brief. The agent is responsible for story breakdown, character design, locations, shot composition, dialogue, voice casting, animation direction, sound, captions, continuity checks and final assembly.

## Current implementation status

- FastAPI service and configuration.
- LLM-backed episode planning endpoint: \`POST /api/v1/episodes/plan\`.
- Normalized shot, dialogue, subtitle and sound-design output; shot timing is scaled to the requested runtime.
- \`POST /api/v1/episodes/assets\` builds reusable character, location and shot asset prompts. This is planning, not image generation.
- \`POST /api/v1/episodes/assets/upload\` validates and normalizes PNG, JPEG and WEBP uploads into PNG assets.
- \`POST /api/v1/episodes/assets/remove-background\` optionally creates transparent character cutouts using the local \`rembg\` package; it never silently treats opaque artwork as transparent.
- \`POST /api/v1/episodes/images/generate\` sends prompts to a local ComfyUI instance (not Gemini), downloads its generated image and normalizes it into the reusable asset library.
- \`POST /api/v1/episodes/assets/generate-pack\` automatically generates all character reference sheets and reusable location backgrounds from an \`EpisodePlan\`, then links the generated files to every shot that uses them. Generation is limited to two simultaneous jobs; partial successes and failures are returned explicitly.
- \`POST /api/v1/episodes/speech\` sends one text line to ElevenLabs and saves the returned MP3 under \`media/audio\`.
- \`POST /api/v1/episodes/speech/batch\` synthesizes shot narration and character dialogue in one batch. A single stable \`narrator_voice_id\` is reused across the whole episode, while each speaking character uses its own stable voice ID from \`voice_assignments\`. It preserves shot/line order and timing hints, with up to three concurrent synthesis requests.
- Batch speech returns separate narration and dialogue audio tracks; it does not yet mix them into a single episode soundtrack or automatically align mouth shapes to audio.
- Configure \`ELEVENLABS_API_KEY\` in local \`.env\`. Never commit or share the key. The endpoint uses the key only on the server.
- Default speech model is \`eleven_multilingual_v2\`; voice and language availability depend on the ElevenLabs account and selected voice.
- \`POST /api/v1/episodes/animate-still\` creates camera motion from still images (\`slow_zoom\`, \`pan_left\`, \`pan_right\`, \`ken_burns\`).
- \`POST /api/v1/episodes/animate-character\` animates independently supplied transparent PNG layers using keyframes and \`wave\`, \`walk\`, \`run\`, \`idle\` presets, including phase offsets for alternating limbs.
- Character animation accepts timed transparent expression and mouth overlays through \`face_cues\`. Cues are manually authored; automatic phoneme extraction and audio-driven lip-sync are not yet implemented.
- Character rigs support timed target-aware facing cues and independent timed head-layer rotation through \`head_orientation_cues\`. Head cues target only layers explicitly marked with \`pose_role: "head"\`, use eased rotation offsets, and leave torso and limb layers unchanged.
- Character/still render outputs are silent MP4 files. FFmpeg must be installed and available on PATH.
- \`GET /api/v1/capabilities\` reports configured provider integrations.


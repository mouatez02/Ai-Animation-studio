# AI Animation Agent

An agent-first system for turning an episode brief or script into a fully produced animated episode. The intended product is an autonomous creative production agent—not a manual animation editor.

## Product direction

The user provides a story, script or episode brief. The agent is responsible for story breakdown, character design, locations, shot composition, dialogue, voice casting, animation direction, sound, captions, continuity checks and final assembly.

## Current implementation status

- FastAPI service and configuration.
- LLM-backed episode planning endpoint: `POST /api/v1/episodes/plan`.
- Normalized shot, dialogue, subtitle and sound-design output; shot timing is scaled to the requested runtime.
- `POST /api/v1/episodes/assets` builds reusable character, location and shot asset prompts. This is planning, not image generation.
- `POST /api/v1/episodes/assets/upload` validates and normalizes PNG, JPEG and WEBP uploads into PNG assets.
- `POST /api/v1/episodes/assets/remove-background` optionally creates transparent character cutouts using the local `rembg` package; it never silently treats opaque artwork as transparent.
- `POST /api/v1/episodes/images/generate` sends prompts to a local ComfyUI instance (not Gemini), downloads its generated image and normalizes it into the reusable asset library.\n- `POST /api/v1/episodes/assets/generate-pack` automatically generates all character reference sheets and reusable location backgrounds from an `EpisodePlan`, then links the generated files to every shot that uses them. Generation is limited to two simultaneous jobs; partial successes and failures are returned explicitly.
- `POST /api/v1/episodes/speech` sends one text line to ElevenLabs and saves the returned MP3 under `media/audio`.
- `POST /api/v1/episodes/speech/batch` synthesizes shot narration and character dialogue in one batch. A single stable `narrator_voice_id` is reused across the whole episode, while each speaking character uses its own stable voice ID from `voice_assignments`. It preserves shot/line order and timing hints, with up to three concurrent synthesis requests.
- Batch speech returns separate narration and dialogue tracks with optional provider character alignment. The episode-audio orchestration mixes narration, dialogue and generated sound effects, runs advisory speech/track-balance/mixed-audio QC, and can generate aligned mouth cues when the lip-sync path is selected. Alignment checks are advisory and do not prove phoneme-level accuracy.
- Configure `ELEVENLABS_API_KEY` in local `.env`. Never commit or share the key. The endpoint uses the key only on the server.
- Default speech model is `eleven_multilingual_v2`; voice and language availability depend on the ElevenLabs account and selected voice.
- `POST /api/v1/episodes/animate-still` creates camera motion from still images (`slow_zoom`, `pan_left`, `pan_right`, `ken_burns`).
- `POST /api/v1/episodes/animate-character` animates independently supplied transparent PNG layers using keyframes and `wave`, `walk`, `run`, `idle` presets, including phase offsets for alternating limbs.
- Character animation accepts timed transparent expression and mouth overlays through `face_cues`. Audio-reactive mouth analysis and provider-timestamp-driven six-shape approximate viseme generation are available through dedicated lip-sync endpoints. The six-shape mapping is heuristic rather than language-aware phoneme recognition; Arabic and other languages still require visual QA.
- Character/still render outputs are silent MP4 files. FFmpeg must be installed and available on PATH.
- `GET /api/v1/capabilities` reports configured provider integrations.

## Generate one voice line

Send `POST /api/v1/episodes/speech`:

```json
{
  "text": "Welcome to our new adventure!",
  "voice_id": "YOUR_ELEVENLABS_VOICE_ID",
  "model_id": "eleven_multilingual_v2",
  "output_format": "mp3_44100_128"
}
```

## Generate all dialogue in an episode

Send `POST /api/v1/episodes/speech/batch` with the complete `EpisodePlan` returned by `/episodes/plan`, plus a mapping from every speaking character ID to an ElevenLabs voice ID:

```json
{
  "plan": {
    "title": "The First Meeting",
    "target_duration_seconds": 30,
    "visual_style": "stylized 2D cartoon",
    "characters": [
      {
        "id": "lina",
        "name": "Lina",
        "appearance_prompt": "A curious girl with a red jacket."
      },
      {
        "id": "pip",
        "name": "Pip",
        "appearance_prompt": "A small orange fox with a blue scarf."
      }
    ],
    "shots": [
      {
        "id": "shot-01",
        "visual_prompt": "Lina meets Pip in a forest clearing.",
        "dialogue": [
          {
            "character_id": "lina",
            "text": "Hello. Who are you?",
            "start_hint_seconds": 1.0
          },
          {
            "character_id": "pip",
            "text": "I'm Pip!",
            "start_hint_seconds": 3.0
          }
        ]
      }
    ]
  },
  "narrator_voice_id": "ONE_STABLE_NARRATOR_VOICE_ID",
  "voice_assignments": {
    "lina": "ELEVENLABS_VOICE_ID_FOR_LINA",
    "pip": "ELEVENLABS_VOICE_ID_FOR_PIP"
  }
}
```

The response contains one audio track for each narration or dialogue segment, including its track type, character ID (for dialogue), shot ID, original order, timing hint and media URL. A narrator voice ID is required when any shot has narration; character voice assignments are required for every character who speaks.

## Requirements and run

- Python 3.11+
- FFmpeg installed and available on PATH
- Copy `.env.example` to `.env`, then configure the LLM endpoint and key plus `ELEVENLABS_API_KEY`.

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
pip install -e .
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs. Never commit or share `.env`.


## Mix voices and sound effects

The soundtrack contains only three kinds of audio: the consistent narrator voice, character dialogue voices, and scene-specific sound effects (SFX). No music or background score is used.

After generating narration and dialogue with `/episodes/speech/batch`, send their returned media URLs to `POST /api/v1/episodes/audio/mix`. Add generated or uploaded sound-effect MP3 files from `media/audio` as additional tracks. Track start times are absolute seconds from the beginning of the episode.

```json
{
  "title": "The First Meeting",
  "duration_seconds": 30,
  "normalize": true,
  "tracks": [
    {
      "audio_url": "/media/audio/voice-narrator.mp3",
      "start_seconds": 0,
      "volume": 1,
      "track_type": "narration"
    },
    {
      "audio_url": "/media/audio/voice-lina.mp3",
      "start_seconds": 4.5,
      "volume": 1,
      "track_type": "dialogue"
    },
    {
      "audio_url": "/media/audio/footsteps.mp3",
      "start_seconds": 2.2,
      "volume": 0.7,
      "track_type": "sfx"
    }
  ]
}
```

The endpoint returns one MP3 soundtrack with the requested duration. Input audio files must already exist in the server's `media/audio` directory. Sound effects will be generated or selected to match each shot; music is intentionally excluded.

## Attach the soundtrack to the rendered video

After creating a silent MP4 with an animation endpoint and mixing the soundtrack, call `POST /api/v1/episodes/audio/mux`:

```json
{
  "video_url": "/media/renders/character-scene.mp4",
  "audio_url": "/media/audio/mix-the-first-meeting.mp3",
  "title": "the-first-meeting-final"
}
```

The endpoint copies the video stream, encodes the soundtrack as AAC, and produces a final MP4 under `media/renders`. The input video and soundtrack must already exist in the corresponding media directories.


## Generate scene-specific sound effects automatically

The episode plan includes timed SFX cues for audible actions. Send the complete plan to `POST /api/v1/episodes/sound-effects/generate` to generate the effects through ElevenLabs. The response returns one audio file per cue with its absolute start time in the episode timeline.

```json
{
  "plan": {
    "title": "The First Meeting",
    "target_duration_seconds": 30,
    "visual_style": "stylized 2D cartoon",
    "characters": [
      {
        "id": "lina",
        "name": "Lina",
        "appearance_prompt": "A young cartoon explorer with a red jacket."
      }
    ],
    "shots": [
      {
        "id": "shot-01",
        "visual_prompt": "Lina walks along a forest path.",
        "action": "Lina takes several careful steps over dry leaves.",
        "duration_hint_seconds": 5,
        "audio_cues": [
          {
            "kind": "sfx",
            "description": "Close, crisp footsteps crunching dry leaves on a forest path, several steady steps, no voices, no music.",
            "start_hint_seconds": 0.4,
            "duration_hint_seconds": 2.5
          }
        ]
      }
    ]
  },
  "max_effects": 60,
  "prompt_influence": 0.5
}
```

The example shows the shape of one cue; use a complete valid EpisodePlan produced by `/episodes/plan` in real requests. Generated SFX files are saved in `media/audio`. Add the returned URLs and absolute `start_seconds` values to the audio-mix request with `track_type: "sfx"`. The supported sound design is intentionally limited to narrator, character dialogue and sound effects—no music.


## One-call episode audio production

Use `POST /api/v1/episodes/audio/produce` to synthesize the narrator and character dialogue, generate every planned SFX cue, and mix all resulting tracks into one MP3. This is the preferred audio workflow when the episode plan is ready. Provide the plan, one stable narrator voice ID and a voice ID for each speaking character. No music is generated or mixed.

The response reports the final MP3 URL, episode duration, voice-track count and SFX count. The final MP4 can then be created with `/episodes/audio/mux` by combining this MP3 with a rendered episode video.

## Assemble rendered shots into one episode

After rendering each shot with `/episodes/animate-still` or `/episodes/animate-character`, call `POST /api/v1/episodes/render`. Provide the rendered clips in story order, their durations, and any per-shot caption cues. The assembler normalizes the output dimensions and frame rate, joins the clips, writes an episode-timed SRT subtitle file, and optionally attaches the finished MP3 soundtrack in the same render operation.

```json
{
  "title": "The First Meeting",
  "fps": 24,
  "width": 1280,
  "height": 720,
  "audio_url": "/media/audio/mix-the-first-meeting.mp3",
  "shots": [
    {
      "shot_id": "shot-01",
      "video_url": "/media/renders/shot-01.mp4",
      "duration_seconds": 5,
      "captions": [
        {
          "text": "One quiet morning...",
          "start_hint_seconds": 0.5,
          "end_hint_seconds": 3
        }
      ]
    },
    {
      "shot_id": "shot-02",
      "video_url": "/media/renders/shot-02.mp4",
      "duration_seconds": 6
    }
  ]
}
```

The response provides the final MP4 URL and a separate SRT subtitle URL. Captions are currently delivered as a subtitle file, not burned into the video. Shot clips must already exist in `media/renders`; this endpoint assembles and normalizes them rather than generating missing artwork or animation.

## Code-driven vector scene rendering

Use `POST /api/v1/episodes/visual-scene/render` to render a scene directly from declarative vector primitives. It draws ellipses, rectangles, rounded rectangles, polygons and lines with Pillow, applies deterministic motion (`float`, `walk_bob`, `sway`, `pulse`), and encodes a silent MP4 with FFmpeg. No image-generation or video-generation API is called. This is the first procedural visual-engine layer; richer character rigs, reusable props, scene lighting and camera composition can build on it.

```json
{
  "title": "A sunny park",
  "duration_seconds": 5,
  "fps": 24,
  "width": 1280,
  "height": 720,
  "background": "#8CC7F0",
  "objects": [
    {
      "id": "sun",
      "kind": "ellipse",
      "x": 1030,
      "y": 70,
      "width": 120,
      "height": 120,
      "fill": "#FFD45A",
      "motion": "pulse"
    },
    {
      "id": "ground",
      "kind": "rectangle",
      "x": 0,
      "y": 520,
      "width": 1280,
      "height": 200,
      "fill": "#65A85D"
    },
    {
      "id": "tree-canopy",
      "kind": "ellipse",
      "x": 180,
      "y": 180,
      "width": 220,
      "height": 210,
      "fill": "#31865B",
      "motion": "sway"
    },
    {
      "id": "trunk",
      "kind": "rounded_rectangle",
      "x": 265,
      "y": 330,
      "width": 55,
      "height": 210,
      "fill": "#805334"
    }
  ]
}
```



## Local AI image generation with ComfyUI

Image generation is integrated as a separate, optional provider. Gemini remains responsible for story and shot planning; it is not used to generate images or video. The image endpoint connects to a locally running ComfyUI server, so no paid cloud image API is required by this integration.

1. Install and start ComfyUI locally with a compatible checkpoint/model.
2. In ComfyUI, build and test an image workflow, then export it using **Save (API Format)**. The endpoint accepts that API-format workflow JSON in the request body.
3. Identify the node ID containing the positive prompt text (usually a CLIP text-encode node). Optionally identify the negative prompt node.
4. Send the workflow and node IDs to `POST /api/v1/episodes/images/generate`:

```json
{
  "prompt": "A friendly stylized 2D cartoon fox, orange fur, blue scarf, full body character reference, clean shapes, consistent proportions, plain light background",
  "negative_prompt": "photorealistic, text, watermark, blurry, extra limbs",
  "workflow": {
    "3": { "class_type": "CLIPTextEncode", "inputs": { "text": "replace this", "clip": ["1", 0] } }
  },
  "positive_node_id": "3",
  "negative_node_id": "4",
  "asset_id": "fox-character",
  "server_url": "http://127.0.0.1:8188",
  "timeout_seconds": 180
}
```

The workflow above is only a shortened shape example, not a complete runnable ComfyUI graph. Use the full workflow exported by your own ComfyUI installation; node IDs and model-loader nodes depend on the installed workflow. The service replaces only the specified prompt input(s), waits for completion, downloads the first generated image, and stores a normalized PNG plus preview under `media/assets`. The returned `file_url` can be supplied as an image asset to the existing animation pipeline (download the local media file name for `/episodes/animate-still`, or split/prepare transparent layers for `/episodes/animate-character`). ComfyUI must be running and reachable from the backend process. This integration does not generate video.


## Generate an episode's visual asset pack in one request

After `POST /api/v1/episodes/plan` returns an `EpisodePlan`, send that plan to `POST /api/v1/episodes/assets/generate-pack` together with the same ComfyUI API-format workflow and prompt node IDs used by `/episodes/images/generate`:

```json
{
  "plan": { "...": "complete EpisodePlan returned by /episodes/plan" },
  "workflow": { "...": "complete ComfyUI API-format workflow" },
  "positive_node_id": "6",
  "negative_node_id": "7",
  "server_url": "http://127.0.0.1:8188",
  "timeout_seconds": 240,
  "include_locations": true
}
```

The service builds the asset bible, generates one canonical reference image for each character and one reusable background per unique location, and returns a shot-to-asset mapping. It runs at most two image jobs concurrently. If individual generations fail, the response retains successful assets, reports failures, and leaves missing asset links out of the affected shots. The generated character references are model-sheet images, not automatically separated rig layers; skeletal animation still requires transparent body-part layers or further segmentation/rigging. Shot compositions are supplied as grounded prompts and asset links; fully automatic per-shot compositing is the next pipeline stage.



## Prepare generated character cutouts for scene compositing

Character reference sheets and generated character images usually have opaque backgrounds, so they cannot be layered cleanly over a separate location image. The optional local cutout endpoint makes this explicit and produces a transparent PNG when the local segmentation model succeeds.

Install the optional dependency in the same Python environment as the API:

```bash
pip install "rembg[cpu]"
```

Then call `POST /api/v1/episodes/assets/remove-background` with the generated asset filename (the filename portion of its `file_url`):

```json
{
  "image_name": "lina-character-a1b2c3.png"
}
```

The response contains a new transparent PNG and preview under `media/assets`. If `rembg` is not installed, the API returns a clear setup error; the core application does not force-install this large optional dependency. Inspect cutouts before using them because AI segmentation can remove fine details or leave edge artifacts.



## Compose a rendered shot from generated assets

Once a location background and transparent character cutouts are available in `media/assets`, call `POST /api/v1/episodes/shots/compose`. The compositor places multiple characters in z-order, applies simple idle/walk/wave motion, optionally moves the camera, and renders a silent MP4. Character coordinates are relative to the frame center; scale is relative to the original cutout size.

```json
{
  "title": "Lina enters the forest",
  "background_image": "forest-background.png",
  "duration_seconds": 5,
  "fps": 24,
  "width": 1280,
  "height": 720,
  "camera_motion": "slow_zoom",
  "characters": [
    {
      "image_name": "lina-cutout-1234567890.png",
      "x": -180,
      "y": 100,
      "scale": 0.8,
      "z_index": 1,
      "motion": "walk",
      "motion_strength": 0.8
    },
    {
      "image_name": "pip-cutout-abcdef1234.png",
      "x": 220,
      "y": 150,
      "scale": 0.45,
      "z_index": 2,
      "motion": "idle"
    }
  ]
}
```

The background may be opaque; each character image must contain real transparency. The endpoint rejects opaque character images rather than placing a rectangular image over the scene. Use `/episodes/assets/remove-background` first when needed. This is an initial 2D shot compositor: it supports placement, simple procedural motion and camera movement, but it does not yet infer poses, animate individual limbs, generate lip-sync, or automatically choose composition coordinates from the shot prompt.


## Automatic episode shot rendering

After generating the episode asset pack and creating transparent character cutouts with `/episodes/assets/remove-background`, call `POST /api/v1/episodes/shots/render-all`. Pass the complete episode plan and asset-pack response, plus a mapping from character asset IDs to transparent cutout filenames. The service matches each shot to its location background, stages its characters, applies basic motion/camera keyword rules, and renders ordered silent MP4 clips. It reports individual shot failures without discarding successful clips.

Example request shape (replace abbreviated objects with the complete API responses):

```json
{
  "plan": { "title": "The First Meeting", "target_duration_seconds": 30, "visual_style": "stylized 2D cartoon", "characters": [], "shots": [] },
  "assets": { "episode_title": "The First Meeting", "generated_assets": [], "shot_assets": [], "generated_count": 0 },
  "character_cutouts": {
    "character-lina": "lina-cutout-1234567890.png"
  },
  "fps": 24,
  "width": 1280,
  "height": 720
}
```

Current limitations: character placement is evenly spaced by default, motion and camera selection use simple keyword rules, and the compositor does not yet infer detailed blocking, articulated poses, facial expressions or lip-sync. Shots without a supplied transparent cutout can still render their available background and characters, with a note explaining the missing cutout.


## AI-directed shot blocking and character acting

The episode planner now returns structured direction for each visible character in a shot: screen position, normalized frame offset, scale, facing direction, gaze target, facial-expression label, body pose, gesture and motion intensity. It also labels shot size and camera motion. The automatic /api/v1/episodes/shots/render-all stage consumes these cues for character placement, scaling, horizontal facing and the currently supported idle/walk/wave motion presets instead of relying only on text keyword guesses.

Example shot fields:

~~~json
{
  "shot_type": "wide",
  "camera_motion": "slow_zoom",
  "acting_cues": [
    {
      "character_id": "fox",
      "screen_position": "left",
      "x": -0.6,
      "y": 0.15,
      "scale": 0.85,
      "facing": "right",
      "gaze": "other_character",
      "expression": "happy",
      "body_pose": "waving",
      "gesture": "Raises one paw in greeting.",
      "intensity": 1.0
    }
  ]
}
~~~

Current renderer limitation: gaze, expression and gesture are preserved as structured direction metadata, but they are not yet visibly animated unless matching face/pose overlay artwork or separated rig layers are supplied. Facing, staging, scale, body-motion presets and camera movement are applied by the current compositor. This avoids claiming facial animation that the renderer cannot yet produce.

The layered character engine now also supports hierarchical rigs through each layer's optional `parent_layer` name. A child layer's position, rotation and scale are composed relative to its parent, so an arm can follow a torso while retaining its own keyframes and motion preset. Parent names must exist, layer names must be unique, and cycles are rejected. This provides transform-based 2D joint attachment; it does not yet deform artwork or automatically infer skeleton joints from generated character images.

The layered character engine supports per-layer `motion_speed` and `motion_phase` controls. These let rig authors offset left/right arms and legs during a walk cycle instead of moving every limb in sync. The walk preset now uses a continuous gait with alternating swing, small horizontal motion and body bounce; wave and idle presets also honor per-layer speed and phase. These controls improve procedural rig motion, but they do not replace a full physics-based or motion-capture animation system.


## Audio-driven mouth animation cues

The new POST /api/v1/episodes/lip-sync/analyze endpoint analyzes an already generated speech MP3 and returns a timeline of alternating open-mouth and closed-mouth PNG overlays. Supply two transparent mouth drawings prepared for the character:

~~~json
{
  "audio_url": "/media/audio/voice-lina.mp3",
  "open_mouth_image": "lina-mouth-open.png",
  "closed_mouth_image": "lina-mouth-closed.png",
  "x": 12,
  "y": -85,
  "z_index": 60,
  "sample_window_ms": 80,
  "sensitivity": 0.035
}
~~~

The response contains timed cues. Copy its cues array into the character's face_cues field in POST /api/v1/episodes/animate-character to render the mouth overlays with the character's layered animation. Each audio track should be analyzed separately for the character who speaks it, using that character's own mouth artwork and placement.

Important limitation: this first lip-sync stage estimates mouth-open/closed states from audio amplitude. It does not yet recognize phonemes or visemes, so it cannot accurately distinguish shapes such as A, O, F or M. It requires two transparent mouth assets and a correctly aligned face position. It is a real audio-reactive timing step, not full phoneme-level lip-sync.


For dialogue clips that begin later in the episode, set start_offset_seconds to the absolute start time of that audio clip. The returned cue start_time and end_time values will then already be positioned on the episode timeline. When combining cues from several speech clips, ensure their intervals do not overlap on the same mouth track, and set the layered character animation duration to cover the final cue time.


## Provider-aligned speech and six-shape viseme cues

The new POST /api/v1/episodes/lip-sync/generate-aligned endpoint requests speech from ElevenLabs using its character-timestamp response and creates an MP3 plus timed mouth-art cues. It requires six transparent PNG files for the character, keyed as rest, open, wide, round, closed and teeth.

~~~json
{
  "text": "Hello! How are you?",
  "voice_id": "YOUR_ELEVENLABS_VOICE_ID",
  "model_id": "eleven_multilingual_v2",
  "viseme_images": {
    "rest": "lina-rest.png",
    "open": "lina-open.png",
    "wide": "lina-wide.png",
    "round": "lina-round.png",
    "closed": "lina-closed.png",
    "teeth": "lina-teeth.png"
  },
  "x": 12,
  "y": -85,
  "z_index": 60
}
~~~

The response returns audio_url and timed cues. Use those cues as face_cues in the layered character animation request and use the returned audio file in the episode audio mix. Keep the same six artwork assets and placement for each character to preserve visual identity.

Accuracy note: provider character timestamps are used for timing, but the current six-shape assignment is a lightweight written-character heuristic, not a language-aware phoneme recognizer. It is an improvement over amplitude-only mouth opening, but should not be described as phoneme-perfect lip-sync. For best results, use a phoneme/viseme aligner in a future upgrade, especially for Arabic speech.


## Automatic procedural viseme artwork

Use POST /api/v1/episodes/lip-sync/viseme-assets to create six transparent PNG mouth overlays for a character without manually drawing each mouth. The generator writes the assets into media/assets and returns their filenames and URLs.

Example request:

~~~json
{
  "character_id": "lina",
  "style": "outlined_cartoon",
  "width": 256,
  "height": 128,
  "mouth_color": "#35191B",
  "outline_color": "#241719",
  "teeth_color": "#FFF8E8",
  "tongue_color": "#D96878"
}
~~~

The six generated names are lina-mouth-rest.png, lina-mouth-open.png, lina-mouth-wide.png, lina-mouth-round.png, lina-mouth-closed.png and lina-mouth-teeth.png. Use them as the viseme_images values in /episodes/lip-sync/generate-aligned.

These are generic procedural mouth shapes, not a full face generator. Their scale, position, outline and palette may need adjustment to match the character illustration. The generator does not alter the character's base image.


### One-call character speech and mouth setup

For a faster workflow, POST /api/v1/episodes/lip-sync/create generates the six procedural transparent mouth PNGs for a character, synthesizes the supplied line with ElevenLabs character timestamps, and returns the audio URL plus timed mouth cues and asset list in one response.

Example:

~~~json
{
  "character_id": "lina",
  "text": "Hello! How are you?",
  "voice_id": "YOUR_ELEVENLABS_VOICE_ID",
  "style": "outlined_cartoon",
  "width": 256,
  "height": 128,
  "x": 12,
  "y": -85,
  "z_index": 60
}
~~~

This removes the manual six-image preparation step for a prototype character. It does not automatically identify the character's face coordinates or recolor the mouth to match the face; those details still need visual review.


## One-call full episode production pipeline

POST /api/v1/episodes/produce orchestrates the current production stages in sequence:

1. Create the episode plan from the brief.
2. Generate canonical character reference sheets and reusable location backgrounds with ComfyUI.
3. Automatically extract transparent character cutouts using the optional local rembg package.
4. Render each shot from its location plate and character cutouts with the current 2D compositor.
5. Generate narrator speech, aligned character dialogue with approximate viseme cues, and story-specific sound effects with ElevenLabs, then mix them.
6. Assemble the ordered shot clips, soundtrack and SRT captions into the final MP4.

The endpoint requires the same ComfyUI API workflow settings as the image-generation endpoint, a narrator voice ID, and one ElevenLabs voice ID for every character that has dialogue. It requires FFmpeg and the optional background-removal dependency:

~~~bash
pip install "rembg[cpu]"
~~~

Example request shape:

~~~json
{
  "episode": {
    "brief": "A curious young inventor discovers a tiny robot in an abandoned workshop and helps it find its way home.",
    "target_duration_seconds": 60,
    "language": "en",
    "visual_style": "expressive stylized 2D cartoon"
  },
  "workflow": {},
  "positive_node_id": "6",
  "negative_node_id": "7",
  "narrator_voice_id": "YOUR_NARRATOR_VOICE_ID",
  "voice_assignments": {
    "inventor": "YOUR_INVENTOR_VOICE_ID",
    "robot": "YOUR_ROBOT_VOICE_ID"
  }
}
~~~

Replace the empty workflow with an exported ComfyUI API-format workflow and use the actual prompt node IDs from that workflow. The API returns the final MP4 URL, subtitle URL, production counts and the generated plan.

Current limitations: the generated character model sheet is used as the source for automatic background removal, so cutout quality can vary and may require review. The current compositor animates whole-character cutouts with simple procedural body motion rather than a full skeletal rig. It now composites timed mouth overlays generated from aligned character speech, but mouth placement requires per-character calibration and the six-shape mapping is approximate, not phoneme-accurate. This is an integrated first-pass pipeline, not yet a fully polished autonomous animation studio. No music is added.


### Timed facial overlays in shot composition

The shot compositor accepts an optional `face_cues` array. Each cue references a transparent PNG in `media/assets`, with a shot-relative start/end time and a position relative to the frame center. During rendering, the compositor places the overlay only on frames inside that interval, after character layers and before camera movement. This supports mouth/viseme swaps and other timed facial overlays when matching artwork and coordinates are supplied.

Example:

~~~json
{
  "background_image": "workshop.png",
  "duration_seconds": 4,
  "characters": [{"image_name": "hero-cutout.png", "x": -80, "y": 70, "scale": 0.9}],
  "face_cues": [
    {"image_name": "hero-mouth-open.png", "start_time": 0.0, "end_time": 0.18, "x": -80, "y": -80},
    {"image_name": "hero-mouth-wide.png", "start_time": 0.18, "end_time": 0.34, "x": -80, "y": -80},
    {"image_name": "hero-mouth-rest.png", "start_time": 0.34, "end_time": 0.8, "x": -80, "y": -80}
  ]
}
~~~

Overlay coordinates are frame-relative, not automatically attached to the character's face. Align them manually to the generated character cutout. The one-call episode pipeline now creates and attaches approximate timed mouth cues automatically for character dialogue; manual shot-relative cues remain available for other facial overlays.


### Passing facial cues through the episode shot renderer

`EpisodeShotRenderRequest` now accepts `face_cues_by_shot`, a dictionary keyed by shot ID. Each value is a list of timed transparent overlay cues. The renderer validates that cue end times fit within the normalized shot duration, then forwards them to the compositor. This lets a speech-alignment stage supply mouth-shape cues without manually rebuilding each shot request.

Cue times are relative to the beginning of the named shot. Overlay positions are relative to the video frame center and must be calibrated to the character's face. The interface is connected from the episode shot renderer to the compositor; exact face-coordinate detection remains future integration work.


### Automatic shot-timeline mapping for character lip-sync

The episode shot-render request also accepts `character_lip_sync_cues`, keyed by character ID. These cues use absolute episode times, such as those returned by aligned speech synthesis. The renderer clips each cue to the shots where that character is visible and converts the times to shot-relative intervals before compositing. A cue crossing a shot boundary is split so its timing remains correct in both clips.

Example request fragment:

~~~json
{
  "character_lip_sync_cues": {
    "lina": [
      {
        "kind": "mouth",
        "image_name": "lina-mouth-open.png",
        "start_time": 9.5,
        "end_time": 10.5,
        "x": -120,
        "y": -90,
        "z_index": 60
      }
    ]
  }
}
~~~

The cue artwork and frame-relative x/y position must already exist and be calibrated. This mapping stage does not synthesize speech or infer the face location; it connects externally generated character cues to the correct shot timelines.


### Automatic aligned dialogue and visemes in full production

The one-call `POST /api/v1/episodes/produce` pipeline now synthesizes each character dialogue line through the aligned ElevenLabs speech endpoint, creates six transparent mouth shapes once per character, and collects absolute episode-timeline viseme cues. Those cues are passed into the shot renderer, clipped to the shots where the character appears, and positioned relative to the AI-staged character center. Narration remains on the stable narrator voice path, while SFX are generated and mixed as before; no music is added.

The full-production request accepts optional `mouth_positions` keyed by character ID. Each entry may contain `x`, `y`, and `z_index`; the default mouth offset is `x=0, y=-100` pixels relative to the character center. Calibrate these values for the generated character artwork because the current character cutout pipeline does not detect facial landmarks. The six viseme categories are approximate mappings from aligned written characters, not phoneme-level recognition, so review the result especially for Arabic speech and expressive acting.


### Procedural eye and eyebrow expressions

The shot renderer now turns non-neutral AI acting expressions (happy, sad, angry, surprised, afraid and curious) into transparent eye/eyebrow overlays. Each expression asset is generated once per character/expression and displayed for that character's shot. The eye/brow overlay sits behind the timed mouth/viseme overlay, so the mouth can continue changing while the expression remains stable for the shot.

The existing `mouth_positions` map is also used as a calibration map for the facial overlays: `x` and `y` offset the face relative to the staged character center, and `z_index` controls overlay order. The eye/brow artwork is a procedural approximation and does not replace or edit the underlying face pixels; inspect its alignment and visual fit on each character. Expressions currently change between shots, not continuously within a shot.


### Final render quality gate

After MP4 assembly, the one-call production pipeline runs FFprobe checks before returning success. It verifies that the output contains a video stream and an audio stream, that duration is within the expected tolerance, that the rendered resolution matches the requested dimensions, and that the generated SRT file exists. If a required check fails, the pipeline returns an error instead of reporting the episode as complete. The report is included as `quality_check` in the production response.

The standalone `POST /api/v1/episodes/qc` endpoint can inspect an existing render. Example:

~~~json
{
  "video_url": "/media/renders/episode-final.mp4",
  "subtitle_url": "/media/captions/episode-final.srt",
  "expected_duration_seconds": 60,
  "expected_width": 1280,
  "expected_height": 720
}
~~~

This gate validates media structure and delivery metadata; it does not yet score visual storytelling, detect character identity drift, inspect lip-sync accuracy, or measure silence/black-frame defects.


The final render quality gate also samples the rendered video at a configurable low rate (default 1 frame/second, capped at 120 samples) and measures near-black frames. The default threshold flags a sampled frame when its average grayscale luminance is at or below 8; the default allowed near-black ratio is 15%. These thresholds are configurable on the standalone QC request. This is a heuristic for detecting blank/black output, not a semantic visual-quality or character-consistency model.


The quality gate also performs a full FFmpeg decode pass over the final video and optional audio streams. Any decode error causes the `full_decode` check to fail, catching damaged packets or truncated media that metadata probing alone may not reveal.


### Role-aware layered character poses

The layered character endpoint supports static `pose_preset` values `standing`, `sitting`, `bending`, `kneeling` and `lying` (default `none`). Set `pose_role` on each separated rig layer to `torso`, `head`, `left_arm`, `right_arm`, `left_leg` or `right_leg`; `other` is the default and receives no pose offset. `pose_strength` blends the authored pose from neutral (0) to full preset (1). Pose offsets are applied locally before parent hierarchy composition, so child layers follow their parent. These are procedural transform presets for separated artwork, not automatic skeleton detection, mesh deformation or contact-aware inverse kinematics. For credible results, supply correctly pivoted and parented body-part PNGs and calibrate each layer.


### Timed smooth character-pose transitions

Each rig layer can define `pose_keyframes`, a time-ordered list of target poses. Entries contain `time`, `preset` (`none`, `standing`, `sitting`, `bending`, `kneeling` or `lying`), optional `strength` (0–1), and optional `easing` (`linear` or `ease_in_out`, default `ease_in_out`). The renderer interpolates local translation and rotation offsets between adjacent targets; the later keyframe selects the easing curve. Before the first keyframe the authored transform is retained, and after the last keyframe the final pose is held. A supplied pose track takes precedence over static pose fields. This is transform interpolation for separated artwork, not inverse kinematics or collision-aware contact solving.


### Coordinated two-character staging cues

The layered character request accepts `interaction_cues` for synchronized horizontal staging between two named root character layers. Each cue specifies `participants`, `action` (`approach` or `separate`), `start_time`, `end_time`, optional `distance` (total relative distance change, default 80 pixels) and `easing` (`linear` or `ease_in_out`). Both participants move symmetrically over the same interval, preserving their individual keyframed transforms and all child-layer hierarchies. Cues for a shared participant cannot overlap. These cues coordinate screen-space spacing only; they do not create physical contact, handshakes, object transfer, gaze targeting or collision-aware interaction.


### Explicit layered-character facing direction

Each `CharacterLayer` accepts `facing` (`left` or `right`, default `right`). The compositor mirrors the supplied transparent artwork horizontally for `left` while preserving its configured pivot position, rotation and scale. Set the direction on each separated rig layer that should mirror; this is a deterministic artwork flip, not automatic gaze tracking, head-only eye direction or a dynamically inferred target. For a complete articulated character, keep the facing value consistent across its body-part layers.


### Target-aware timed character facing

The layered character request accepts `facing_cues` to temporarily orient a named root character toward another named root character. Each cue specifies `character`, `target`, `start_time` and `end_time`. During the cue, the compositor compares the characters' resolved horizontal positions on each frame and mirrors the subject's complete rig subtree (`left` when the target is to its left, otherwise `right`). The authored per-layer `facing` values resume outside the cue. Both names must identify distinct root layers, cue intervals for the same subject cannot overlap, and cue timing must fit the animation duration. This is screen-space horizontal facing only: it does not rotate eyes or head independently, estimate gaze, or infer physical contact.


### Independent timed head orientation

Each layered-character request may include `head_orientation_cues`. A cue names one rig layer explicitly marked with `pose_role: "head"`, and supplies `start_time`, `end_time`, `angle_degrees` (−75 to 75) and optional `easing` (`linear` or `ease_in_out`). The renderer applies a time-scaled rotation offset to that head layer only; torso, arms and legs retain their authored transforms. The offset returns to the authored head rotation outside the cue interval. Cues for the same head layer cannot overlap. This is a 2D pivot rotation for supplied separated artwork, not 3D neck articulation, eye tracking or automatic face landmark detection.


### Independent timed 2D eye-gaze cues

The layered character request accepts `eye_gaze_cues` targeting a separated rig layer explicitly marked with `pose_role: "eyes"`. Each cue supplies a layer name, `start_time`, `end_time`, horizontal `x` offset (−30 to 30 pixels), vertical `y` offset (−20 to 20 pixels), and optional `easing` (`linear` or `ease_in_out`). The renderer offsets only that eye-art layer; head and body transforms are not modified. Eye layers can be parented to the head for normal rig attachment, but cue offsets are applied in frame/screen space after hierarchy resolution. Cues for the same eye layer cannot overlap and must fit within the animation duration. This is a deterministic 2D artwork translation, not pupil detection, eye segmentation, 3D gaze estimation or automatic target tracking. Supply a separated eye/iris asset and calibrate its pivot and offsets.


### Timed facial-overlay opacity and transitions

Each layered-character `face_cues` item now supports `opacity` (0–1, default 1), `fade_in_seconds` and `fade_out_seconds` (both default 0). The compositor scales the transparent PNG alpha channel per frame, applying linear fades at the cue boundaries while preserving the supplied artwork and z-order. Fade durations cannot exceed the cue interval. This provides smooth visual entrances and exits for expression and mouth overlays; it does not generate expression artwork or infer facial motion.


### Timed procedural eye blinks

The layered-character request accepts `blink_cues` for separated eye artwork layers marked with `pose_role: "eyes"`. Each cue specifies `layer`, `start_time`, `end_time`, optional `closed_scale` (0.01–0.5, default 0.08) and `easing` (`linear` or `ease_in_out`). The compositor vertically compresses only the named eye artwork toward its configured pivot and restores its authored scale by the end of the cue. Blink cues for the same layer cannot overlap and must fit inside the animation duration. This is a 2D squash of supplied eye artwork, not eyelid generation, eye detection or automatic blink prediction.


### Natural timed blink profiles

A layered-character `blink_cues` item also accepts `hold_closed_fraction` (0–0.5, default 0). This controls the fraction of the cue interval spent at the fully closed eye scale, splitting the remaining time evenly between closing and reopening. Keep the default for a continuous symmetric blink; use a small positive fraction for a brief closed-eye hold. The value is validated and applies only to the named separated eye-art layer.


### Target-aware timed eye gaze

The layered-character request accepts `eye_target_cues` to make a separated eye-art layer track another named layer as their positions change. Each cue specifies the eye `layer`, a `target` layer, `start_time` and `end_time`, optional maximum horizontal/vertical offsets (`max_x` up to 30 px and `max_y` up to 20 px), a `reference_distance` (20–1000 px, default 160), and optional easing. The renderer derives a bounded screen-space offset from the live target-to-eye vector on each frame, so moving targets remain trackable. The eye layer must have `pose_role: "eyes"`; target names must exist; overlapping gaze tracks on the same eye layer are rejected. This is 2D layer-position tracking, not pupil segmentation, 3D gaze estimation or anatomical eye rotation.


### Timed virtual-camera moves

Shot compositions accept `camera_cues` for authored camera moves on the shot timeline. Each cue defines `start_time`, `end_time`, a target `zoom` (1.0–1.5), normalized `pan_x`/`pan_y` crop offsets (−1 to 1), and optional `linear` or `ease_in_out` easing. The camera interpolates from the previous framing, holds the last framing between cues and after the final cue, and keeps the output resolution unchanged. Camera cues must fit within the shot duration and cannot overlap. When `camera_cues` is supplied it takes precedence over the legacy `camera_motion` preset; omit it to retain existing preset behavior. This is a 2D virtual-camera crop, not a 3D camera or parallax system.

### Synchronized facial acting beats

Layered-character requests accept `facial_acting_cues` to author one coordinated performance beat instead of scheduling head, eye and blink tracks separately. Each cue identifies a root `character` and a `start_time`/`end_time`, then optionally targets a rig `head_layer` (role `head`) with `head_angle_degrees`, an `eye_layer` (role `eyes`) with `eye_x`/`eye_y`, and/or a `blink_layer` (role `eyes`). Head and gaze offsets follow a smooth rise-and-fall envelope and return to the authored pose; an optional blink is centered at `blink_at_fraction` of the beat and lasts `blink_duration_fraction` of its interval. The blink uses `closed_scale` for its minimum vertical eye scale. Target layers must belong to the named root character, cue intervals for one character cannot overlap, and acting cues cannot overlap existing head, eye or blink tracks on the same layer. This is deterministic 2D rig-layer acting control; it does not infer emotions or generate expression artwork.


### Viseme transition stabilization

Aligned speech lip-sync requests accept `min_viseme_duration_ms` (20–150 ms, default 45). After provider character timestamps are grouped into the six approximate mouth shapes, any shorter transient run is merged into an adjacent run: leading short runs merge forward, while later short runs merge backward. This reduces one-frame-like mouth flicker while preserving the original overall speech interval and contiguous cue timing. Increase the threshold for steadier, less detailed mouth motion; reduce it to retain brief shapes. This is temporal smoothing only and does not improve the underlying letter-to-viseme phonetic approximation.


### Per-track audio fades and timeline bounds

Each item in `POST /api/v1/episodes/audio/mix` may now set `end_seconds`, `fade_in_seconds` and `fade_out_seconds`. Start and end are absolute episode-timeline times; the mixer trims the source to that interval, applies the fades, then places it on the episode timeline. Fade durations default to zero, preserving existing requests. Track intervals must fit inside the episode, and the sum of both fades cannot exceed the track interval.

Example SFX track:

```json
{
  "audio_url": "/media/audio/footsteps.mp3",
  "start_seconds": 2.2,
  "end_seconds": 7.5,
  "volume": 0.7,
  "fade_in_seconds": 0.25,
  "fade_out_seconds": 0.8,
  "track_type": "sfx"
}
```

Use these controls for gentle SFX entrances/exits and to shape dialogue or narration clips without editing the source MP3. They are deterministic per-track fades; automatic speech-driven ducking and loudness automation remain separate future work.


### Shot-to-shot crossfade transitions

The episode render request accepts the transition_after_seconds field on each shot. A positive value creates a video crossfade into the following shot; zero preserves a hard cut and the existing concat path. The final shot cannot define a transition, and each overlap must be shorter than both adjacent shots. Episode duration is reduced by the sum of the overlaps, and SRT caption offsets follow the shortened timeline so captions remain aligned through transitions.

Example:

~~~json
{
  "shot_id": "shot-01",
  "video_url": "/media/renders/shot-01.mp4",
  "duration_seconds": 5,
  "transition_after_seconds": 0.6
}
~~~

Crossfades are rendered with FFmpeg's 2D video fade transition after normalizing the shot frame rate and dimensions. The episode soundtrack remains on its own timeline and is attached as before; this feature does not crossfade audio between separate shot files.


### Speech-aware music ducking

Audio mix requests may set `duck_music_under_speech: true` and classify background beds with `track_type: "music"`. Narration and dialogue tracks become the sidechain key, automatically reducing music while speech is present and allowing it to recover between lines. Sound effects remain an independent layer. The default is false, preserving the existing static-volume mix behavior.

Example:

~~~json
{
  "duration_seconds": 30,
  "duck_music_under_speech": true,
  "tracks": [
    {"audio_url": "/media/audio/voice.mp3", "track_type": "dialogue"},
    {"audio_url": "/media/audio/score.mp3", "track_type": "music", "volume": 0.8},
    {"audio_url": "/media/audio/door.mp3", "track_type": "sfx", "start_seconds": 12}
  ]
}
~~~

The mixer uses FFmpeg sidechain compression with a fixed speech-keyed attack/release profile. It is an automatic mix utility rather than a per-word or manually keyframed volume envelope.


### Per-effect sound design controls

Each planned `audio_cues` entry can specify `volume` (0–2, default 0.8), `fade_in_seconds` and `fade_out_seconds` (both default 0). These settings are preserved from the shot plan through sound-effect generation into the final FFmpeg mix, allowing quiet ambience, prominent one-shot effects, and softer effect tails without changing dialogue or character voice levels. Fade durations cannot exceed the effect duration. The episode soundtrack remains voice, narration and sound effects only; no background music is added.


Sound-effect cue offsets are authored relative to their shot's duration hint. When the episode planner normalizes shot lengths to the target runtime, each cue's local start offset is scaled by the same shot-specific factor before it is placed on the absolute episode timeline. This keeps effects synchronized with the rendered shot timing when the overall episode duration differs from the sum of authored shot durations.


### Audio quality inspection

The final render QC endpoint analyzes embedded audio with FFmpeg. It reports measured mean and peak levels, fails the quality gate when peak level reaches the clipping threshold (-0.10 dBFS), and reports silence intervals lasting at least two seconds below -50 dBFS for human review. Silence is informational rather than an automatic failure because pauses may be intentional. The check covers narrator, character dialogue and SFX; no background music is added.


### Audio QC: trailing silence

A final silence interval that continues to the end of the media is closed using the duration reported by FFprobe. The QC report therefore includes its measured duration instead of leaving the interval incomplete.


### Audio/video stream duration QC

When FFprobe reports durations for both the video and audio streams, final render QC reports each stream duration and their absolute difference. The `audio_video_duration` check fails when the streams differ by more than `duration_tolerance_seconds` (1 second by default). The check is omitted when either stream-level duration is unavailable; the overall container-duration check remains separate.


### Subtitle timing quality control

When an SRT subtitle file is supplied to final render QC, cue timestamp lines are validated. The report includes valid cue count, malformed blocks and cues extending beyond media duration. The subtitle timing check fails for an empty/invalid subtitle file or cues outside the media timeline; the configured duration tolerance applies at the media end boundary.


### Shot composition integrity checks

The pre-render shot composition QC verifies that every staged character has a safe, readable, non-empty transparent cutout before estimating its visible alpha bounds in frame. Missing, unsafe, unreadable and fully transparent cutouts now fail the check instead of being silently skipped. Severe frame clipping fails QC; moderate clipping and heavy character overlap remain warnings because overlap may be intentional in acted scenes.


Subtitle QC also reports overlapping cues and cues whose start times are out of sequence. Overlaps are surfaced for editorial review because simultaneous captions can be intentional; out-of-order cue timing fails the subtitle timing gate.


### Episode plan integrity preflight

The `inspect_episode_plan_integrity` service provides a non-mutating structural preflight report for an `EpisodePlan`. It detects duplicate character/shot identifiers, undefined or duplicate staged characters, acting cues without a staged character, dialogue speakers that are not staged, and dialogue, narration or caption timing outside the authored shot. Sound-effect cues extending beyond a shot are reported as warnings because an effect tail may intentionally bridge a cut. The report separates errors from warnings and does not reject or rewrite the plan; it does not assess story quality, artistic quality or visual identity.

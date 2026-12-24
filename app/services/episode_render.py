"""Assemble pre-rendered shot clips and timed captions into an episode MP4."""
import asyncio
from pathlib import Path
import shutil
import subprocess
import uuid

from app.core.config import get_settings
from app.models.episode_render import EpisodeRenderRequest


def _srt_time(seconds: float) -> str:
    milliseconds = max(0, round(seconds * 1000))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, millis = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{whole_seconds:02},{millis:03}"


def _shot_offsets(request: EpisodeRenderRequest) -> list[float]:
    offsets = []
    offset = 0.0
    for shot in request.shots:
        offsets.append(offset)
        offset += shot.duration_seconds - shot.transition_after_seconds
    return offsets


def _write_text_file(path: Path, content: str) -> None:
    """Write a generated text artifact and remove it if the write fails partway through."""
    try:
        path.write_text(content, encoding="utf-8")
    except BaseException:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _write_srt(request: EpisodeRenderRequest, path: Path) -> None:
    blocks: list[str] = []
    index = 1
    for shot, offset in zip(request.shots, _shot_offsets(request)):
        for cue in shot.captions:
            start = offset + cue.start_hint_seconds
            end = offset + cue.end_hint_seconds
            caption = " ".join(cue.text.replace("\r", " ").replace("\n", " ").split())
            blocks.append(f"{index}\n{_srt_time(start)} --> {_srt_time(end)}\n{caption}")
            index += 1
    _write_text_file(path, "\n\n".join(blocks) + ("\n" if blocks else ""))


def _caption_filter(width: int, height: int, subtitle_filename: str) -> str:
    """Build a libass subtitle filter with conservative portrait-safe margins."""
    margin_left = round(width * 0.06)
    margin_right = round(width * 0.06)
    margin_bottom = round(height * 0.20) + round(height * 0.015)
    font_size = max(24, round(width * 0.044))
    style = (
        f"FontName=Arial,FontSize={font_size},PrimaryColour=&H00FFFFFF,"
        f"OutlineColour=&H00000000,BorderStyle=1,Outline=3,Shadow=1,"
        f"Alignment=2,MarginV={margin_bottom},MarginL={margin_left},MarginR={margin_right}"
    )
    return f"subtitles=filename={subtitle_filename}:force_style='{style}'"


async def render_episode_async(request: EpisodeRenderRequest) -> dict:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg was not found. Install FFmpeg and add it to PATH.")

    media_dir = get_settings().media_dir.resolve()
    render_dir = (media_dir / "renders").resolve()
    render_dir.mkdir(parents=True, exist_ok=True)
    shot_paths: list[Path] = []
    for shot in request.shots:
        filename = shot.video_url.rsplit("/", 1)[-1]
        path = (render_dir / filename).resolve()
        if path.parent != render_dir or not path.is_file():
            raise ValueError(f"Rendered shot does not exist: {filename}")
        shot_paths.append(path)

    audio_path = None
    if request.audio_url:
        audio_dir = (media_dir / "audio").resolve()
        audio_name = request.audio_url.rsplit("/", 1)[-1]
        audio_path = (audio_dir / audio_name).resolve()
        if audio_path.parent != audio_dir or not audio_path.is_file():
            raise ValueError(f"Episode soundtrack does not exist: {audio_name}")

    safe_title = "".join(c if c.isalnum() or c in "-_" else "-" for c in request.title).strip("-_")[:48] or "episode"
    token = uuid.uuid4().hex[:10]
    output_name = f"episode-{safe_title}-{token}.mp4"
    output_path = render_dir / output_name
    subtitle_dir = (media_dir / "captions").resolve()
    subtitle_dir.mkdir(parents=True, exist_ok=True)
    subtitle_name = f"episode-{safe_title}-{token}.srt"
    subtitle_path = subtitle_dir / subtitle_name
    burn_in_path = render_dir / f".burn-{token}.srt"
    if request.burn_captions:
        _write_srt(request, burn_in_path)
    duration = sum(shot.duration_seconds - shot.transition_after_seconds for shot in request.shots)
    has_transitions = any(shot.transition_after_seconds for shot in request.shots)

    command = [ffmpeg, "-y", "-loglevel", "error"]
    for path in shot_paths:
        command.extend(["-i", str(path)])
    if audio_path:
        command.extend(["-i", str(audio_path)])

    concat_path = render_dir / f".concat-{token}.txt"
    if has_transitions:
        filters = []
        for index, shot in enumerate(request.shots):
            filters.append(
                f"[{index}:v:0]trim=duration={shot.duration_seconds:.3f},settb=AVTB,setpts=PTS-STARTPTS,"
                f"fps={request.fps},scale={request.width}:{request.height}:force_original_aspect_ratio=decrease,"
                f"pad={request.width}:{request.height}:(ow-iw)/2:(oh-ih)/2,format=yuv420p[v{index}]"
            )
        current_label = "v0"
        accumulated_duration = request.shots[0].duration_seconds
        for index, shot in enumerate(request.shots[:-1]):
            next_label = f"v{index + 1}"
            output_label = f"x{index}"
            overlap = shot.transition_after_seconds
            if overlap:
                offset = accumulated_duration - overlap
                filters.append(
                    f"[{current_label}][{next_label}]xfade=transition=fade:"
                    f"duration={overlap:.3f}:offset={offset:.3f}[{output_label}]"
                )
                current_label = output_label
                accumulated_duration += request.shots[index + 1].duration_seconds - overlap
            else:
                filters.append(
                    f"[{current_label}][{next_label}]concat=n=2:v=1:a=0[{output_label}]"
                )
                current_label = output_label
                accumulated_duration += request.shots[index + 1].duration_seconds
        if request.burn_captions:
            filters.append(
                f"[{current_label}]{_caption_filter(request.width, request.height, burn_in_path.name)}[captioned]"
            )
            current_label = "captioned"
        command.extend(["-filter_complex", ";".join(filters), "-map", f"[{current_label}]"])
    else:
        def concat_quote(path: Path) -> str:
            return str(path).replace("\\", "/").replace("'", "'\\''")

        try:
            _write_text_file(
                concat_path,
                "".join(f"file '{concat_quote(path)}'\n" for path in shot_paths),
            )
        except BaseException:
            # A preceding burn-in subtitle belongs to this same invocation.
            try:
                burn_in_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        command = [
            ffmpeg, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
            "-i", str(concat_path),
        ]
        if audio_path:
            command.extend(["-i", str(audio_path)])
        command.extend(["-map", "0:v:0"])
        video_filter = (
            f"scale={request.width}:{request.height}:force_original_aspect_ratio=decrease,"
            f"pad={request.width}:{request.height}:(ow-iw)/2:(oh-ih)/2,fps={request.fps},format=yuv420p"
        )
        if request.burn_captions:
            video_filter += "," + _caption_filter(request.width, request.height, burn_in_path.name)
        command.extend(["-vf", video_filter])

    command.extend([
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-t", f"{duration:.3f}",
    ])
    if audio_path:
        audio_input_index = len(shot_paths) if has_transitions else 1
        command.extend(["-map", f"{audio_input_index}:a:0", "-c:a", "aac", "-b:a", "192k", "-shortest"])
    else:
        command.append("-an")
    command.extend(["-movflags", "+faststart", str(output_path)])

    process = None
    try:
        process = await asyncio.create_subprocess_exec(
            *command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(render_dir),
        )
        try:
            _, stderr = await asyncio.wait_for(process.communicate(), timeout=1200)
        except asyncio.TimeoutError as exc:
            await _kill_and_reap_process(process)
            output_path.unlink(missing_ok=True)
            raise RuntimeError(
                "FFmpeg episode assembly timed out after 1200 seconds."
            ) from exc
        if process.returncode != 0:
            output_path.unlink(missing_ok=True)
            error_text = stderr.decode("utf-8", errors="replace")
            raise RuntimeError(
                f"FFmpeg episode assembly failed: {error_text[-1800:]}"
            )
    except BaseException:
        # Includes task cancellation: never leave this invocation's FFmpeg
        # process alive or its partial MP4 on disk.
        if process is not None and process.returncode is None:
            await _kill_and_reap_process(process)
        output_path.unlink(missing_ok=True)
        raise
    finally:
        concat_path.unlink(missing_ok=True)
        burn_in_path.unlink(missing_ok=True)

    try:
        _write_srt(request, subtitle_path)
    except Exception:
        # These names include this invocation's unique token; preserve the
        # original error if best-effort cleanup itself encounters an OS error.
        for generated_path in (output_path, subtitle_path):
            try:
                generated_path.unlink(missing_ok=True)
            except OSError:
                pass
        raise

    return {
        "title": request.title,
        "video_url": f"/media/renders/{output_name}",
        "subtitle_url": f"/media/captions/{subtitle_name}",
        "duration_seconds": round(duration, 3),
        "shot_count": len(request.shots),
        "fps": request.fps,
        "resolution": f"{request.width}x{request.height}",
        "audio_included": audio_path is not None,
        "captions_burned_in": request.burn_captions,
    }



async def _kill_and_reap_process(process) -> None:
    """Best-effort kill and fully reap one FFmpeg child process."""
    if process.returncode is None:
        try:
            process.kill()
        except ProcessLookupError:
            # It exited between the returncode check and kill().
            pass
    await asyncio.shield(process.communicate())


def render_episode(request: EpisodeRenderRequest) -> dict:
    """Synchronous compatibility wrapper; async callers should await render_episode_async."""
    return asyncio.run(render_episode_async(request))

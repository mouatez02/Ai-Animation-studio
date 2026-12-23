"""Safe persistence helpers for generated media assets."""
import os
import uuid
from pathlib import Path


def persist_audio_asset(directory: Path, prefix: str, content: bytes) -> Path:
    """Atomically publish generated audio without overwriting another asset."""
    if (
        not isinstance(prefix, str)
        or not prefix
        or any(character not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for character in prefix)
    ):
        raise ValueError("Audio asset prefix must contain only letters, numbers, hyphens or underscores.")
    if not isinstance(content, bytes):
        raise TypeError("Audio asset content must be bytes.")

    directory.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex
    output_path = directory / f"{prefix}-{token}.mp3"
    temporary_path = directory / f".{token}.tmp"
    published_identity = None
    try:
        with temporary_path.open("xb") as output:
            output.write(content)
            output.flush()
            os.fsync(output.fileno())
        staged_stat = temporary_path.stat(follow_symlinks=False)
        os.link(temporary_path, output_path)
        published_identity = (staged_stat.st_dev, staged_stat.st_ino)
        temporary_path.unlink()
    except BaseException:
        temporary_path.unlink(missing_ok=True)
        if published_identity is not None:
            try:
                current = output_path.stat(follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                if (current.st_dev, current.st_ino) == published_identity:
                    output_path.unlink(missing_ok=True)
        raise
    return output_path


def persist_media_assets(directory: Path, assets: dict[str, bytes]) -> dict[str, Path]:
    """Stage a related set of assets before publishing; roll back the set on failure."""
    if not assets:
        raise ValueError("At least one media asset is required.")
    if len(set(assets)) != len(assets) or any(
        not isinstance(name, str)
        or not name
        or name in {".", ".."}
        or "\x00" in name
        or Path(name).name != name
        for name in assets
    ):
        raise ValueError("Media asset names must be unique plain filenames.")
    directory.mkdir(parents=True, exist_ok=True)
    existing = [name for name in assets if (directory / name).exists()]
    if existing:
        raise FileExistsError(f"Media asset destination already exists: {existing[0]}")
    staged: dict[str, Path] = {}
    published: list[tuple[Path, int, int]] = []
    token = uuid.uuid4().hex
    try:
        for name, content in assets.items():
            if not isinstance(content, bytes):
                raise TypeError("Media asset content must be bytes.")
            temporary = directory / f".{name}.{token}.tmp"
            # Register the path before any I/O so a partial write/fsync failure
            # is covered by the same cleanup path as later staging failures.
            staged[name] = temporary
            with temporary.open("xb") as output:
                output.write(content)
                output.flush()
                os.fsync(output.fileno())
        for name, temporary in staged.items():
            destination = directory / name
            # A hard link publishes atomically only if the destination is absent.
            # Unlike replace(), it cannot overwrite a file created after preflight.
            staged_stat = temporary.stat(follow_symlinks=False)
            os.link(temporary, destination)
            published.append((destination, staged_stat.st_dev, staged_stat.st_ino))
        for temporary in staged.values():
            temporary.unlink()
        return {name: directory / name for name in assets}
    except BaseException:
        for temporary in staged.values():
            temporary.unlink(missing_ok=True)
        for destination, device, inode in published:
            try:
                current = destination.stat(follow_symlinks=False)
            except FileNotFoundError:
                continue
            # Preserve a replacement already visible at the identity check. The check
            # and unlink are not a portable compare-and-unlink primitive, so this
            # narrows (but cannot eliminate) the final path-swap race.
            if current.st_dev == device and current.st_ino == inode:
                destination.unlink(missing_ok=True)
        raise


def cleanup_generated_audio(paths, directory: Path) -> None:
    """Best-effort removal of only direct-child MP3 files under the audio directory."""
    root = Path(directory).resolve()
    for raw_path in paths:
        try:
            path = Path(raw_path)
            if path.name != str(path) and not path.is_absolute():
                continue
            if path.name in {"", ".", ".."} or path.suffix.lower() != ".mp3":
                continue
            candidate = path if path.is_absolute() else root / path
            if candidate.is_symlink() or candidate.resolve(strict=False).parent != root:
                continue
            candidate.unlink(missing_ok=True)
        except (OSError, RuntimeError, ValueError, TypeError):
            # Cleanup must never replace the generation/mixing exception.
            continue


def cleanup_generated_images(urls, directory: Path) -> None:
    """Best-effort removal of invocation-owned direct-child PNG assets."""
    root = Path(directory).resolve()
    for url in urls:
        try:
            if not isinstance(url, str) or not url.startswith("/media/assets/"):
                continue
            filename = url.removeprefix("/media/assets/")
            if (
                not filename
                or filename in {".", ".."}
                or "/" in filename
                or "\\" in filename
                or Path(filename).name != filename
                or Path(filename).suffix.lower() != ".png"
            ):
                continue
            candidate = root / filename
            if candidate.is_symlink() or candidate.resolve(strict=False).parent != root:
                continue
            candidate.unlink(missing_ok=True)
        except (OSError, RuntimeError, ValueError, TypeError):
            continue

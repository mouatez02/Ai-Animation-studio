"""Safe persistence helpers for generated media assets."""
import os
import uuid
from pathlib import Path


def persist_audio_asset(directory: Path, prefix: str, content: bytes) -> Path:
    """Atomically publish generated audio so failed writes never leave a final-looking file."""
    directory.mkdir(parents=True, exist_ok=True)
    output_path = directory / f"{prefix}-{uuid.uuid4().hex[:12]}.mp3"
    temporary_path = directory / f".{output_path.name}.tmp"
    try:
        with temporary_path.open("xb") as output:
            output.write(content)
            output.flush()
            os.fsync(output.fileno())
        temporary_path.replace(output_path)
    except BaseException:
        temporary_path.unlink(missing_ok=True)
        output_path.unlink(missing_ok=True)
        raise
    return output_path

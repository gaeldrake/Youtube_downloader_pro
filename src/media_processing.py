"""Small, shell-free FFmpeg post-processing helpers.

The downloader already uses yt-dlp post-processors for audio extraction,
subtitles and thumbnails.  This module handles the additional operations from
the Facebook reference: trimming, compression, text watermarks and conversion.
No operation is enabled by default, so existing YouTube/Pinterest jobs keep
their current behavior.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Callable, Optional


CancelFlag = Optional[Callable[[], bool]]


class MediaProcessingError(RuntimeError):
    """Raised when a requested FFmpeg operation cannot be completed."""


def ffmpeg_available() -> bool:
    return bool(shutil.which("ffmpeg"))


def _check_cancelled(cancel_flag: CancelFlag):
    if cancel_flag and cancel_flag():
        raise MediaProcessingError("Cancelled by user")


def run_ffmpeg(arguments: list[str], cancel_flag: CancelFlag = None) -> None:
    """Run FFmpeg without a shell and surface a useful error on failure."""
    _check_cancelled(cancel_flag)
    if not ffmpeg_available():
        raise MediaProcessingError("FFmpeg is required for this post-processing operation")
    try:
        process = subprocess.Popen(
            ["ffmpeg", *arguments],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise MediaProcessingError(f"Could not start FFmpeg: {exc}") from exc

    deadline = time.monotonic() + 3600
    try:
        while True:
            _check_cancelled(cancel_flag)
            if time.monotonic() > deadline:
                process.kill()
                process.communicate()
                raise MediaProcessingError("FFmpeg timed out after 3600 seconds")
            try:
                # communicate(timeout=...) drains both pipes while FFmpeg is
                # running; polling poll() alone can deadlock on verbose output.
                _stdout, stderr = process.communicate(timeout=0.2)
                break
            except subprocess.TimeoutExpired:
                continue
        _check_cancelled(cancel_flag)
    except Exception:
        if process.poll() is None:
            process.kill()
        process.communicate()
        raise
    if process.returncode != 0:
        detail = (stderr or "").strip().splitlines()
        suffix = f": {detail[-1][-500:]}" if detail else ""
        raise MediaProcessingError(f"FFmpeg failed (exit {process.returncode}){suffix}")
    _check_cancelled(cancel_flag)


def _output_path(filepath: str, operation: str, extension: Optional[str] = None) -> Path:
    source = Path(filepath)
    ext = extension if extension is not None else source.suffix
    if not ext.startswith("."):
        ext = "." + ext
    candidate = source.with_name(f"{source.stem}_{operation}{ext}")
    if candidate.resolve() == source.resolve():
        candidate = source.with_name(f"{source.stem}_{operation}_output{ext}")
    counter = 1
    while candidate.exists():
        candidate = source.with_name(
            f"{source.stem}_{operation}_{counter}{ext}"
        )
        counter += 1
    return candidate


def _require_input(filepath: str) -> Path:
    source = Path(filepath)
    if not source.is_file():
        raise MediaProcessingError(f"Downloaded file not found: {filepath}")
    return source


def trim_video(
    filepath: str,
    start: Optional[str] = None,
    end: Optional[str] = None,
    cancel_flag: CancelFlag = None,
) -> str:
    """Trim a video with FFmpeg and return the new file path."""
    if not start and not end:
        return filepath
    source = _require_input(filepath)
    output = _output_path(str(source), "trimmed")
    arguments = ["-y", "-i", str(source)]
    if start:
        arguments.extend(["-ss", str(start)])
    if end:
        arguments.extend(["-to", str(end)])
    arguments.extend(["-c", "copy", "-avoid_negative_ts", "1", str(output)])
    run_ffmpeg(arguments, cancel_flag)
    if not output.is_file():
        raise MediaProcessingError("FFmpeg did not create the trimmed file")
    return str(output)


def compress_video(
    filepath: str,
    crf: int = 28,
    cancel_flag: CancelFlag = None,
) -> str:
    """Compress a video using H.264/AAC while retaining the original file."""
    source = _require_input(filepath)
    try:
        quality = max(0, min(51, int(crf)))
    except (TypeError, ValueError) as exc:
        raise MediaProcessingError("Compression CRF must be an integer from 0 to 51") from exc
    output = _output_path(str(source), "compressed")
    arguments = [
        "-y", "-i", str(source),
        "-c:v", "libx264", "-crf", str(quality), "-preset", "medium",
        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
        str(output),
    ]
    run_ffmpeg(arguments, cancel_flag)
    if not output.is_file():
        raise MediaProcessingError("FFmpeg did not create the compressed file")
    return str(output)


def _escape_drawtext_path(value: str) -> str:
    return value.replace("\\", "/").replace("'", "\\'").replace(":", "\\:")


def add_watermark(
    filepath: str,
    text: str,
    cancel_flag: CancelFlag = None,
) -> str:
    """Add a semi-transparent text watermark using a temporary text file."""
    if not text:
        return filepath
    source = _require_input(filepath)
    output = _output_path(str(source), "watermarked")
    temporary_name = ""
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8",
        ) as handle:
            handle.write(str(text))
            temporary_name = handle.name
        watermark_path = _escape_drawtext_path(temporary_name)
        drawtext = (
            f"drawtext=textfile='{watermark_path}':fontsize=24:"
            "fontcolor=white@0.7:x=10:y=H-th-10:"
            "borderw=2:bordercolor=black@0.5"
        )
        arguments = [
            "-y", "-i", str(source), "-vf", drawtext,
            "-c:a", "copy", str(output),
        ]
        run_ffmpeg(arguments, cancel_flag)
    finally:
        if temporary_name:
            try:
                os.unlink(temporary_name)
            except OSError:
                pass
    if not output.is_file():
        raise MediaProcessingError("FFmpeg did not create the watermarked file")
    return str(output)


def convert_video(
    filepath: str,
    target_format: str,
    cancel_flag: CancelFlag = None,
) -> str:
    """Convert a video to a supported container/codec format."""
    source = _require_input(filepath)
    target = (target_format or "").lower().strip().lstrip(".")
    allowed = {"avi", "mkv", "mov", "webm", "gif", "flv", "wmv", "mp4", "ts"}
    if target not in allowed:
        raise MediaProcessingError(f"Unsupported video format: {target or '(empty)'}")
    if source.suffix.lower().lstrip(".") == target:
        return str(source)
    output = _output_path(str(source), "converted", target)
    if target == "gif":
        arguments = [
            "-y", "-i", str(source), "-vf", "fps=15,scale=480:-1:flags=lanczos",
            "-loop", "0", str(output),
        ]
    elif target == "webm":
        arguments = [
            "-y", "-i", str(source), "-c:v", "libvpx-vp9", "-crf", "30",
            "-b:v", "0", "-c:a", "libopus", str(output),
        ]
    else:
        arguments = ["-y", "-i", str(source), "-c", "copy", str(output)]
    run_ffmpeg(arguments, cancel_flag)
    if not output.is_file():
        raise MediaProcessingError("FFmpeg did not create the converted file")
    return str(output)


def apply_post_processing(
    filepath: str,
    config: dict,
    cancel_flag: CancelFlag = None,
) -> str:
    """Apply only the optional operations requested in ``config``."""
    if not filepath or (config.get("type") == "audio"):
        return filepath
    current = filepath
    start = config.get("trim_start") or ""
    end = config.get("trim_end") or ""
    if start or end:
        current = trim_video(current, start, end, cancel_flag)
    if config.get("compress"):
        current = compress_video(current, config.get("compress_crf", 28), cancel_flag)
    if config.get("watermark_text"):
        current = add_watermark(current, str(config["watermark_text"]), cancel_flag)
    if config.get("convert_to"):
        current = convert_video(current, str(config["convert_to"]), cancel_flag)
    return current

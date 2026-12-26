"""Command-line interface for YouTube, Facebook, Instagram and yt-dlp URLs.

This module deliberately imports Qt only through :mod:`main` when GUI mode is
requested.  ``python main.py --help`` and ``python -m src.cli --help`` therefore
work in a minimal Python environment as well.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

from .instagram import (
    InstagramCancelled, apply_instagram_network_options,
    download_instagram_profile, download_instagram_thumbnail,
)
from .media_processing import MediaProcessingError, apply_post_processing
from .utils import (
    DEFAULT_USER_AGENT, extract_instagram_id, fmt_dur, instagram_kind,
    is_facebook_url, is_instagram_profile_url, is_instagram_url, is_pinterest_url,
    normalize_instagram_url, parse_human_bytes, sanitize_filename, validate_url,
)


def default_data_dir() -> Path:
    """Locate the same per-user data directory used by the Qt application."""
    override = os.environ.get("YTDLP_PRO_DATA_DIR")
    if override:
        return Path(override).expanduser()
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / "YTDLPro" / "YouTube Downloader Pro"


def _load_history(path: Path) -> list[dict]:
    try:
        with path.open(encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, list):
            return [entry for entry in data[-1000:] if isinstance(entry, dict)]
    except (OSError, ValueError, TypeError):
        pass
    return []


def _save_history(path: Path, entries: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(entries[-1000:], handle, indent=2, ensure_ascii=False)
    os.replace(temporary, path)


def _add_history(path: Path, entry: dict):
    entries = _load_history(path)
    entry["timestamp"] = datetime.now().isoformat()
    entries.append(entry)
    _save_history(path, entries)


def export_history_csv(history_path: Path, destination: Path) -> bool:
    entries = _load_history(history_path)
    try:
        with destination.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow([
                "Date", "Titre", "URL", "Fichier", "Taille (MB)",
                "Durée", "Qualité", "Audio", "Succès",
            ])
            for entry in reversed(entries):
                size = entry.get("filesize", 0) or 0
                duration = entry.get("duration", "") or ""
                if isinstance(duration, (int, float)) and duration:
                    duration = fmt_dur(duration)
                writer.writerow([
                    entry.get("timestamp", ""), entry.get("title", ""),
                    entry.get("url", ""), entry.get("final_path", "") or "",
                    round(size / (1024 * 1024), 1) if size else 0,
                    duration, entry.get("quality", "") or "",
                    "Oui" if entry.get("type") == "audio" else "Non",
                    "Oui" if entry.get("status") == "completed" else "Non",
                ])
        return True
    except (OSError, TypeError, ValueError):
        return False


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="youtube-downloader-pro",
        description="Download YouTube/Facebook/Instagram media with yt-dlp and optional FFmpeg processing.",
        epilog=(
            "Examples:\n"
            "  %(prog)s 'https://www.facebook.com/watch/?v=123'\n"
            "  %(prog)s 'https://www.instagram.com/reel/ABC/' --audio-only\n"
            "  %(prog)s --instagram-profile @username --instagram-profile-limit 10\n"
            "  %(prog)s URL --audio-only -af mp3 -aq 192\n"
            "  %(prog)s URL --trim-start 00:30 --compress --crf 26\n"
            "  %(prog)s --info URL\n"
            "  %(prog)s --history\n"
            "  python main.py --gui"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("url", nargs="?", help="Media URL (YouTube, Facebook or Instagram)")
    parser.add_argument("--gui", action="store_true", help="Launch the PySide6 interface")
    parser.add_argument(
        "--instagram-profile", metavar="USERNAME_OR_URL",
        help="Download public videos from an Instagram profile (requires instaloader)",
    )
    parser.add_argument(
        "--instagram-profile-limit", type=int, default=0, metavar="N",
        help="Maximum public profile videos to download; 0 means all (default: 0)",
    )
    parser.add_argument(
        "--instagram-metadata", action="store_true",
        help="Save Instagram JSON metadata and embed metadata with FFmpeg",
    )
    parser.add_argument(
        "--instagram-thumbnail", action="store_true",
        help="Save a separate Instagram thumbnail",
    )
    parser.add_argument(
        "--thumbnail-only", action="store_true",
        help="Download only the thumbnail of an Instagram media URL",
    )
    parser.add_argument(
        "--batch-file", metavar="FILE",
        help="Download media URLs listed one per line in FILE",
    )
    parser.add_argument("-o", "--output", help="Output directory")
    parser.add_argument("-q", "--quality", help="best, hd, sd, worst, or a height such as 720p")
    parser.add_argument("-r", "--resolution", help="Resolution, for example 720p or 1080p")
    parser.add_argument("-n", "--name", help="Custom output filename (without extension)")
    parser.add_argument("--video-format", default="mp4", help="Video container (default: mp4)")
    audio = parser.add_argument_group("audio and subtitles")
    audio.add_argument("--audio-only", action="store_true", help="Extract audio only")
    audio.add_argument("-af", "--audio-format", default="mp3", help="Audio codec (default: mp3)")
    audio.add_argument("-aq", "--audio-quality", default="192", help="Audio bitrate (default: 192)")
    audio.add_argument("--write-subtitles", action="store_true", help="Write subtitles")
    audio.add_argument("--sub-langs", default="fr,en", help="Comma-separated subtitle languages")
    audio.add_argument("--embed-thumbnail", action="store_true", help="Embed the thumbnail")
    post = parser.add_argument_group("FFmpeg post-processing")
    post.add_argument("--trim-start", help="FFmpeg trim start (HH:MM:SS)")
    post.add_argument("--trim-end", help="FFmpeg trim end (HH:MM:SS)")
    post.add_argument("--clip-start", help="yt-dlp download range start")
    post.add_argument("--clip-end", help="yt-dlp download range end")
    post.add_argument("--compress", action="store_true", help="Compress the downloaded video")
    post.add_argument("--crf", type=int, default=28, help="Compression CRF, 0–51")
    post.add_argument("--watermark", help="Text watermark")
    post.add_argument("--convert", help="Target video format")
    network = parser.add_argument_group("network")
    network.add_argument("--proxy", help="Proxy URL")
    network.add_argument("--cookies", help="Browser used for cookies")
    network.add_argument("--cookie-file", help="Netscape cookie file")
    network.add_argument("--limit-speed", help="Rate limit, for example 500K or 1M")
    network.add_argument("--user-agent", help="Custom HTTP User-Agent")
    parser.add_argument("--info", action="store_true", help="Show metadata without downloading")
    parser.add_argument("--history", action="store_true", help="Show download history")
    parser.add_argument("--export-csv", metavar="FILE", help="Export history to CSV")
    parser.add_argument("--history-file", help="History JSON path (default: app data directory)")
    parser.add_argument("--data-dir", help="Application data directory")
    return parser


def _yt_dlp():
    try:
        import yt_dlp
    except ImportError as exc:
        raise RuntimeError(
            "yt-dlp is required for CLI downloads. Install it with: "
            "python -m pip install yt-dlp"
        ) from exc
    return yt_dlp


def _source_for_url(url: str) -> str:
    if is_facebook_url(url):
        return "facebook"
    if is_instagram_url(url) or is_instagram_profile_url(url):
        return "instagram"
    if is_pinterest_url(url):
        return "pinterest"
    return "youtube"


def _instagram_config(args) -> dict:
    return {
        "user_agent": getattr(args, "user_agent", "") or "",
        "proxy_url": getattr(args, "proxy", "") or "",
        "proxy": getattr(args, "proxy", "") or "",
        "cookies_browser": getattr(args, "cookies", "") or "",
        "cookie_file": getattr(args, "cookie_file", "") or "",
        "rate_limit_kbps": getattr(args, "limit_speed", "") or 0,
        "instagram_profile_limit": getattr(args, "instagram_profile_limit", 0),
        "instagram_save_metadata": getattr(args, "instagram_metadata", False),
        "instagram_save_thumbnail": getattr(args, "instagram_thumbnail", False),
    }


def _network_options(args) -> dict:
    options = {}
    if args.proxy:
        options["proxy"] = args.proxy
    if args.cookies:
        options["cookiesfrombrowser"] = (args.cookies,)
    elif args.cookie_file:
        options["cookiefile"] = args.cookie_file
    if args.limit_speed:
        rate = parse_human_bytes(args.limit_speed)
        if rate is None:
            raise ValueError("Invalid rate limit; use values such as 500K or 1M")
        options["ratelimit"] = rate
    if args.user_agent:
        options["http_headers"] = {
            "User-Agent": args.user_agent,
            "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.7",
        }
    return options


def _base_options(args) -> dict:
    options = {
        "quiet": True,
        "no_warnings": True,
        "retries": 3,
        "fragment_retries": 3,
        "noplaylist": True,
        "windowsfilenames": True,
        "socket_timeout": 30,
    }
    options.update(_network_options(args))
    if is_facebook_url(args.url or "") and "http_headers" not in options:
        options["http_headers"] = {
            "User-Agent": DEFAULT_USER_AGENT,
            "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.7",
        }
    if is_instagram_url(args.url or ""):
        instagram_config = _instagram_config(args)
        if "ratelimit" in options:
            # _network_options has already converted the CLI value to bytes/s.
            instagram_config["rate_limit_kbps"] = 0
        options = apply_instagram_network_options(options, instagram_config)
    return options


def _format_spec(args) -> str:
    if args.audio_only:
        return "bestaudio/best"
    quality = (args.resolution or args.quality or "best").lower()
    if quality == "best":
        return "bestvideo+bestaudio/best"
    if quality == "hd":
        return "bestvideo[height>=720]+bestaudio/best[height>=720]/best"
    if quality == "sd":
        return "bestvideo[height<=480]+bestaudio/best[height<=480]/best"
    if quality == "worst":
        return "worstvideo+worstaudio/worst"
    match = re.search(r"(\d+)", quality)
    height = match.group(1) if match else "1080"
    return (
        f"bestvideo[height<={height}]+bestaudio/"
        f"best[height<={height}]/best"
    )


def _find_file(
    ydl, info: dict, output_dir: Path, audio_only: bool, audio_format: str,
    video_format: str = "mp4",
) -> str:
    requested = [
        Path(download["filepath"]) for download in info.get("requested_downloads") or []
        if download.get("filepath")
    ]
    prepared_files = []
    try:
        prepared = Path(ydl.prepare_filename(info))
        extensions = (
            [audio_format] if audio_only
            else [video_format, "mp4", "mkv", "webm", "mov", "avi"]
        )
        prepared_files = [prepared] + [prepared.with_suffix("." + ext.lstrip("."))
                                      for ext in extensions]
    except Exception:
        pass
    candidates = list(dict.fromkeys(prepared_files + requested))
    existing = [path for path in candidates if path.is_file()]
    expected = (audio_format if audio_only else video_format).lower().lstrip(".")
    matching = [path for path in existing if path.suffix.lower().lstrip(".") == expected]
    pool = matching or existing
    if pool:
        return str(max(pool, key=lambda path: path.stat().st_mtime))
    # Some yt-dlp versions do not expose requested_downloads after a
    # post-processor.  Restrict the fallback to completed media in the output
    # folder, never to temporary `.part`/`.ytdl` files.
    try:
        files = [
            path for path in output_dir.iterdir()
            if path.is_file() and path.suffix not in (".part", ".ytdl", ".temp")
        ]
        recent = [path for path in files if path.stat().st_mtime >= datetime.now().timestamp() - 120]
        if recent:
            return str(max(recent, key=lambda path: path.stat().st_mtime))
    except OSError:
        pass
    return str(requested[0]) if requested else (str(candidates[0]) if candidates else "")


def _download_instagram_thumbnail(args, history_path: Path) -> int:
    output_dir = Path(args.output or (default_data_dir() / "downloads")).expanduser()
    output_dir.mkdir(parents=True, exist_ok=True)
    yt_dlp = _yt_dlp()
    try:
        result = download_instagram_thumbnail(
            args.url, str(output_dir), config=_instagram_config(args),
            yt_dlp_module=yt_dlp,
        )
        info = result.get("info") or {}
        final_path = result.get("final_path", "")
        _add_history(history_path, {
            "title": info.get("title") or args.url,
            "url": args.url, "type": "thumbnail", "quality": "thumbnail",
            "format": Path(final_path).suffix.lstrip(".") if final_path else "",
            "status": "completed", "filesize": result.get("filesize", 0) or 0,
            "source": "instagram", "media_type": "thumbnail",
            "instagram_id": info.get("id") or extract_instagram_id(args.url) or "",
            "instagram_kind": instagram_kind(args.url) or "post",
            "duration": info.get("duration") or "", "final_path": final_path,
            "error": "",
        })
        print(f"\nThumbnail complete: {final_path}")
        return 0
    except InstagramCancelled:
        print("\nCancelled by user.", file=sys.stderr)
        return 130
    except Exception as exc:
        _add_history(history_path, {
            "title": args.url, "url": args.url, "type": "thumbnail",
            "quality": "thumbnail", "format": "", "status": "failed",
            "filesize": 0, "source": "instagram", "media_type": "thumbnail",
            "instagram_id": extract_instagram_id(args.url) or "",
            "instagram_kind": instagram_kind(args.url) or "post",
            "duration": "", "final_path": "", "error": str(exc),
        })
        print(f"Thumbnail download failed: {exc}", file=sys.stderr)
        return 1


def _download(args, history_path: Path) -> int:
    if is_instagram_profile_url(args.url or ""):
        print("Instagram profile URLs require --instagram-profile; they are not media downloads.", file=sys.stderr)
        return 2
    if getattr(args, "thumbnail_only", False):
        if not is_instagram_url(args.url or ""):
            print("--thumbnail-only requires an Instagram media URL.", file=sys.stderr)
            return 2
        args.url = normalize_instagram_url(args.url) or args.url
        return _download_instagram_thumbnail(args, history_path)
    if not validate_url(args.url or ""):
        print("Invalid or unsupported URL.", file=sys.stderr)
        return 2
    if is_instagram_url(args.url):
        args.url = normalize_instagram_url(args.url) or args.url
    yt_dlp = _yt_dlp()
    output_dir = Path(args.output or (default_data_dir() / "downloads")).expanduser()
    output_dir.mkdir(parents=True, exist_ok=True)
    name = sanitize_filename(args.name) if args.name else "%(title).80s_%(id)s"
    outtmpl = str(output_dir / f"{name}.%(ext)s")
    options = _base_options(args)
    options.update({
        "format": _format_spec(args),
        "outtmpl": outtmpl,
        "merge_output_format": None if args.audio_only else args.video_format.lower(),
        "writethumbnail": args.embed_thumbnail or getattr(args, "instagram_thumbnail", False),
        "writesubtitles": args.write_subtitles,
        "writeautomaticsub": args.write_subtitles,
        "subtitleslangs": [lang.strip() for lang in args.sub_langs.split(",") if lang.strip()],
    })
    if is_instagram_url(args.url):
        options["noplaylist"] = True
        if getattr(args, "instagram_metadata", False):
            options["writeinfojson"] = True
    if args.clip_start or args.clip_end:
        def seconds(value):
            parts = [int(part) for part in (value or "0").split(":")]
            while len(parts) < 3:
                parts.insert(0, 0)
            return parts[-3] * 3600 + parts[-2] * 60 + parts[-1]
        options["download_ranges"] = yt_dlp.utils.download_range_func(
            None, [(seconds(args.clip_start), seconds(args.clip_end) if args.clip_end else None)],
        )
        options["force_keyframes_at_cuts"] = True

    postprocessors = []
    if args.audio_only:
        audio_quality = re.search(r"\d+", str(args.audio_quality))
        postprocessors.append({
            "key": "FFmpegExtractAudio", "preferredcodec": args.audio_format.lower(),
            "preferredquality": audio_quality.group(0) if audio_quality else str(args.audio_quality),
        })
    if args.embed_thumbnail:
        postprocessors.extend([{"key": "EmbedThumbnail"}, {"key": "FFmpegMetadata"}])
    if args.write_subtitles:
        postprocessors.append({"key": "FFmpegEmbedSubtitle"})
    if getattr(args, "instagram_metadata", False) and not any(
            pp.get("key") == "FFmpegMetadata" for pp in postprocessors):
        postprocessors.append({"key": "FFmpegMetadata", "add_metadata": True})
    if postprocessors:
        options["postprocessors"] = postprocessors

    def hook(status):
        if status.get("status") == "downloading":
            downloaded = status.get("downloaded_bytes", 0) or 0
            total = status.get("total_bytes") or status.get("total_bytes_estimate") or 0
            percent = downloaded / total * 100 if total else 0
            print(f"\r{percent:6.1f}%  {status.get('_percent_str', '')}", end="", flush=True)
        elif status.get("status") == "finished":
            print("\r100.0%  downloaded; post-processing…", flush=True)

    options["progress_hooks"] = [hook]
    config = {
        "type": "audio" if args.audio_only else "video",
        "trim_start": args.trim_start or "", "trim_end": args.trim_end or "",
        "compress": args.compress, "compress_crf": args.crf,
        "watermark_text": args.watermark or "", "convert_to": args.convert or "",
    }
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(args.url, download=True)
            if not info:
                raise RuntimeError("No video information returned")
            final_path = _find_file(
                ydl, info, output_dir, args.audio_only, args.audio_format, args.video_format,
            )
            if (args.trim_start or args.trim_end or args.compress
                    or args.watermark or args.convert):
                if not final_path or not Path(final_path).is_file():
                    raise MediaProcessingError("Downloaded file not found for FFmpeg post-processing")
                final_path = apply_post_processing(final_path, config)
        size = Path(final_path).stat().st_size if final_path and Path(final_path).is_file() else 0
        source = _source_for_url(args.url)
        _add_history(history_path, {
            "title": info.get("title") or args.url,
            "url": args.url,
            "type": config["type"],
            "quality": args.resolution or args.quality or ("192" if args.audio_only else "best"),
            "format": args.audio_format if args.audio_only else args.video_format,
            "status": "completed", "filesize": size,
            "source": source, "media_type": config["type"],
            "instagram_id": (info.get("id") or extract_instagram_id(args.url) or "")
            if source == "instagram" else "",
            "instagram_kind": (instagram_kind(args.url) or "") if source == "instagram" else "",
            "duration": info.get("duration") or "", "final_path": final_path,
            "error": "",
        })
        print(f"\nDownload complete: {final_path or output_dir}")
        return 0
    except KeyboardInterrupt:
        print("\nCancelled by user.", file=sys.stderr)
        return 130
    except Exception as exc:
        _add_history(history_path, {
            "title": args.url, "url": args.url,
            "type": config["type"], "quality": args.quality or "best",
            "format": args.audio_format if args.audio_only else args.video_format,
            "status": "failed", "filesize": 0, "source": _source_for_url(args.url),
            "media_type": config["type"],
            "instagram_id": (extract_instagram_id(args.url) or "")
            if _source_for_url(args.url) == "instagram" else "",
            "instagram_kind": (instagram_kind(args.url) or "")
            if _source_for_url(args.url) == "instagram" else "",
            "duration": "", "final_path": "", "error": str(exc),
        })
        print(f"Download failed: {exc}", file=sys.stderr)
        return 1


def _show_info(args) -> int:
    if is_instagram_profile_url(args.url or ""):
        print("Instagram profile URLs require --instagram-profile; they are not media downloads.", file=sys.stderr)
        return 2
    if not validate_url(args.url or ""):
        print("Invalid or unsupported URL.", file=sys.stderr)
        return 2
    if is_instagram_url(args.url):
        args.url = normalize_instagram_url(args.url) or args.url
    yt_dlp = _yt_dlp()
    options = _base_options(args)
    options.update({"skip_download": True, "extract_flat": False, "noplaylist": True})
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(args.url, download=False) or {}
        if not info:
            print("No media information returned.", file=sys.stderr)
            return 1
        print(f"Title:    {info.get('title', 'N/A')}")
        print(f"Uploader: {info.get('uploader') or info.get('channel') or 'N/A'}")
        print(f"Duration: {info.get('duration', 'N/A')}")
        print(f"Views:    {info.get('view_count', 'N/A')}")
        print(f"ID:       {info.get('id', 'N/A')}")
        return 0
    except Exception as exc:
        print(f"Could not fetch information: {exc}", file=sys.stderr)
        return 1


def _download_instagram_profile_cli(args, history_path: Path) -> int:
    output_dir = Path(args.output or (default_data_dir() / "downloads")).expanduser()
    output_dir.mkdir(parents=True, exist_ok=True)
    try:
        result = download_instagram_profile(
            args.instagram_profile, str(output_dir), config=_instagram_config(args),
        )
        _add_history(history_path, {
            "title": f"Instagram profile @{result.get('username', '')}",
            "url": args.instagram_profile, "type": "video", "quality": "profile",
            "format": "", "status": "completed", "filesize": 0,
            "source": "instagram", "media_type": "profile",
            "instagram_id": "", "instagram_kind": "profile",
            "instagram_username": result.get("username", ""),
            "duration": "", "final_path": result.get("output_dir", ""),
            "error": "",
        })
        profile = result.get("profile") or {}
        print(
            f"Instagram profile complete: {result.get('count', 0)} video(s) "
            f"saved to {result.get('output_dir', output_dir)}"
        )
        if profile:
            print(
                f"Profile: {profile.get('full_name') or result.get('username', '')} | "
                f"{profile.get('followers', 0)} followers | "
                f"{profile.get('mediacount', 0)} posts"
            )
        return 0
    except InstagramCancelled:
        print("Cancelled by user.", file=sys.stderr)
        return 130
    except Exception as exc:
        _add_history(history_path, {
            "title": f"Instagram profile {args.instagram_profile}",
            "url": args.instagram_profile, "type": "video", "quality": "profile",
            "format": "", "status": "failed", "filesize": 0,
            "source": "instagram", "media_type": "profile", "duration": "",
            "final_path": "", "error": str(exc),
        })
        print(f"Instagram profile download failed: {exc}", file=sys.stderr)
        return 1


def _show_history(path: Path):
    entries = _load_history(path)
    if not entries:
        print("No downloads in history.")
        return
    for index, entry in enumerate(reversed(entries), 1):
        status = "✓" if entry.get("status") == "completed" else "✗"
        print(f"{status} {index}. {entry.get('title', 'Unknown')}")
        print(f"   {entry.get('timestamp', '')}  {entry.get('url', '')}")
        if entry.get("final_path"):
            print(f"   {entry['final_path']}")


def main(argv: Optional[list[str]] = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.gui:
        from main import _run_gui
        return _run_gui()
    data_dir = Path(args.data_dir).expanduser() if args.data_dir else default_data_dir()
    history_path = Path(args.history_file).expanduser() if args.history_file else data_dir / "history.json"
    if not args.output:
        args.output = str(data_dir / "downloads")
    if args.export_csv:
        destination = Path(args.export_csv).expanduser()
        if export_history_csv(history_path, destination):
            print(f"History exported to {destination}")
            return 0
        print("Could not export history.", file=sys.stderr)
        return 1
    if args.history:
        _show_history(history_path)
        return 0
    try:
        if args.instagram_profile:
            if args.url or args.batch_file:
                print("Use either --instagram-profile or a media URL/batch file, not both.", file=sys.stderr)
                return 2
            return _download_instagram_profile_cli(args, history_path)
        if args.batch_file:
            if args.url:
                print("Use either a positional URL or --batch-file, not both.", file=sys.stderr)
                return 2
            try:
                lines = Path(args.batch_file).expanduser().read_text(encoding="utf-8-sig").splitlines()
            except OSError as exc:
                print(f"Could not read batch file: {exc}", file=sys.stderr)
                return 2
            urls = [line.strip() for line in lines if line.strip() and not line.strip().startswith("#")]
            if not urls:
                print("The batch file contains no URLs.", file=sys.stderr)
                return 2
            failed = 0
            for url in urls:
                args.url = url
                if is_instagram_profile_url(url):
                    print(f"Skipped profile URL (use --instagram-profile): {url}", file=sys.stderr)
                    failed += 1
                    continue
                result = _show_info(args) if args.info else _download(args, history_path)
                failed += 1 if result else 0
            return 1 if failed else 0
        if not args.url:
            parser.print_help()
            return 0
        if args.info:
            return _show_info(args)
        return _download(args, history_path)
    except (RuntimeError, ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


def cli_mode(argv: Optional[list[str]] = None) -> int:
    """Reference-compatible entry point for callers that use ``cli_mode``."""
    return main(argv)


if __name__ == "__main__":
    sys.exit(main())

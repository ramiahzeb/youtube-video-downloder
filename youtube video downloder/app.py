from __future__ import annotations

import os
import re
import shutil
import tempfile
from typing import Any
from urllib.parse import parse_qs, urlparse

from flask import Flask, jsonify, render_template, request, send_file
from werkzeug.utils import secure_filename
from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError


app = Flask(__name__)

TARGET_QUALITIES = [144, 240, 360, 480, 720, 1080]
RECOMMENDED_QUALITIES = {720, 1080}
FFMPEG_LOCATION = "tools/ffmpeg/bin"
FFMPEG_EXE = os.path.join(app.root_path, "tools", "ffmpeg", "bin", "ffmpeg.exe")
YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
}


def is_youtube_url(url: str) -> bool:
    """Return True when the URL looks like a public YouTube video link."""
    parsed = urlparse(url.strip())
    host = parsed.netloc.lower()

    if host not in YOUTUBE_HOSTS or parsed.scheme not in {"http", "https"}:
        return False

    if host == "youtu.be":
        return bool(parsed.path.strip("/"))

    query = parse_qs(parsed.query)
    return bool(query.get("v") or re.match(r"^/(shorts|embed)/[^/]+", parsed.path))


def friendly_error(error: Exception) -> tuple[str, int]:
    """Convert yt-dlp errors into messages that are useful for visitors."""
    message = str(error).lower()

    if "private" in message:
        return "This video is private. Only public videos can be inspected.", 403
    if "unavailable" in message or "removed" in message:
        return "This video is unavailable or has been removed.", 404
    if "copyright" in message or "blocked" in message:
        return "This video is blocked in this region or by the owner.", 403
    if "unsupported url" in message:
        return "Please paste a valid YouTube video URL.", 400

    return "We could not read this video. Check the link and try again.", 400


def format_size(size: int | None) -> str:
    if not size:
        return "Unknown size"

    units = ["B", "KB", "MB", "GB"]
    value = float(size)
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} {unit}"
        value /= 1024

    return "Unknown size"


def format_duration(seconds: int | None) -> str:
    if not seconds:
        return "Unknown"

    hours, remainder = divmod(int(seconds), 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def has_portable_ffmpeg() -> bool:
    """Use only the project-local FFmpeg binary, never the global PATH."""
    return os.path.isfile(FFMPEG_EXE)


def missing_ffmpeg_message() -> str:
    return "FFmpeg is missing. Download FFmpeg and place ffmpeg.exe inside tools/ffmpeg/bin."


def format_type(item: dict[str, Any]) -> str:
    has_video = item.get("vcodec") not in {None, "none"}
    has_audio = item.get("acodec") not in {None, "none"}

    if has_video and has_audio:
        return "video_with_audio"
    if has_video:
        return "video_only"
    if has_audio:
        return "audio_only"
    return "unknown"


def normalize_format(item: dict[str, Any]) -> dict[str, Any] | None:
    """Keep only useful downloadable formats and reshape them for the UI."""
    kind = format_type(item)
    if kind == "unknown":
        return None

    height = item.get("height")
    quality = f"{height}p" if height else "Audio only"
    size = item.get("filesize") or item.get("filesize_approx")
    ext = (item.get("ext") or "unknown").upper()
    fps = item.get("fps")
    note = item.get("format_note") or item.get("quality") or ""
    vcodec = item.get("vcodec") or "none"
    acodec = item.get("acodec") or "none"
    is_mp4_h264 = ext == "MP4" and vcodec.startswith(("avc1", "h264"))
    is_m4a_aac = ext == "M4A" and acodec.startswith(("mp4a", "aac"))

    return {
        "formatId": item.get("format_id"),
        "type": kind,
        "quality": quality,
        "height": height or 0,
        "extension": ext,
        "fps": fps,
        "note": str(note),
        "size": format_size(size),
        "vcodec": vcodec,
        "acodec": acodec,
        "isTargetQuality": bool(height in TARGET_QUALITIES) if height else True,
        "isRecommended": bool(height in RECOMMENDED_QUALITIES and is_mp4_h264),
        "willMergeAudio": kind == "video_only",
        "prefersMp4": bool(is_mp4_h264 or is_m4a_aac),
    }


def sorted_formats(raw_formats: list[dict[str, Any]]) -> list[dict[str, Any]]:
    type_order = {"video_with_audio": 0, "video_only": 1, "audio_only": 2}
    formats = [item for item in (normalize_format(f) for f in raw_formats) if item]

    formats = [
        item for item in formats if item["formatId"] and item["type"] in type_order
    ]

    formats.sort(
        key=lambda item: (
            not item["isRecommended"],
            type_order[item["type"]],
            -int(item["height"] or 0),
            not item["prefersMp4"],
            item["extension"],
            item["formatId"],
        )
    )
    return formats


def find_format(info: dict[str, Any], format_id: str) -> dict[str, Any] | None:
    for item in info.get("formats") or []:
        if str(item.get("format_id")) == format_id:
            return item
    return None


def build_format_selector(format_id: str, selected: dict[str, Any]) -> str:
    """Use yt-dlp merging when the chosen YouTube format has no audio."""
    if format_type(selected) == "video_only":
        return f"{format_id}+bestaudio[ext=m4a]/{format_id}+bestaudio"
    return format_id


def final_download_path(download_dir: str) -> str | None:
    files = []
    for name in os.listdir(download_dir):
        path = os.path.join(download_dir, name)
        if os.path.isfile(path) and not name.endswith((".part", ".ytdl")):
            files.append(path)

    if not files:
        return None

    mp4_path = os.path.join(download_dir, "download.mp4")
    if mp4_path in files:
        return mp4_path

    return max(files, key=lambda path: os.path.getmtime(path))


def extract_video_info(url: str) -> dict[str, Any]:
    options = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": True,
        "socket_timeout": 15,
    }

    with YoutubeDL(options) as ydl:
        return ydl.extract_info(url, download=False)


@app.get("/")
def home():
    return render_template("index.html")


@app.post("/api/info")
def video_info():
    data = request.get_json(silent=True) or {}
    url = str(data.get("url", "")).strip()

    if not is_youtube_url(url):
        return jsonify({"error": "Please paste a valid YouTube video URL."}), 400

    try:
        info = extract_video_info(url)
    except DownloadError as error:
        message, status = friendly_error(error)
        return jsonify({"error": message}), status
    except Exception:
        return jsonify({"error": "Something went wrong while reading this video."}), 500

    formats = sorted_formats(info.get("formats") or [])
    if not formats:
        return jsonify({"error": "No downloadable formats were found for this video."}), 404

    payload = {
        "title": info.get("title") or "Untitled video",
        "thumbnail": info.get("thumbnail"),
        "duration": format_duration(info.get("duration")),
        "webpageUrl": info.get("webpage_url") or url,
        "qualities": [f"{quality}p" for quality in TARGET_QUALITIES],
        "ffmpegAvailable": has_portable_ffmpeg(),
        "formats": formats,
    }
    return jsonify(payload)


@app.post("/api/download")
def download_file():
    data = request.get_json(silent=True) or {}
    url = str(data.get("url", "")).strip()
    format_id = str(data.get("formatId", "")).strip()

    if not is_youtube_url(url):
        return jsonify({"error": "Please paste a valid YouTube video URL."}), 400
    if not format_id:
        return jsonify({"error": "Choose a download format first."}), 400

    try:
        info = extract_video_info(url)
    except DownloadError as error:
        message, status = friendly_error(error)
        return jsonify({"error": message}), status
    except Exception:
        return jsonify({"error": "Could not inspect this video before downloading."}), 500

    selected = find_format(info, format_id)
    if not selected:
        return jsonify({"error": "That format is no longer available. Fetch formats again."}), 404

    selected_type = format_type(selected)
    ffmpeg_available = has_portable_ffmpeg()
    if selected_type == "video_only" and not ffmpeg_available:
        return jsonify({"error": missing_ffmpeg_message()}), 500

    download_dir = tempfile.mkdtemp(prefix="tubesave-")
    selector = build_format_selector(format_id, selected)
    title = secure_filename(info.get("title") or "youtube-video") or "youtube-video"
    extension = "mp4" if selected_type != "audio_only" else "m4a"
    download_name = f"{title[:80]}.{extension}"

    options = {
        "format": selector,
        "format_sort": ["res", "ext:mp4:m4a", "vcodec:h264", "acodec:aac"],
        "merge_output_format": "mp4",
        "outtmpl": os.path.join(download_dir, "download.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "socket_timeout": 20,
    }
    if ffmpeg_available:
        options["ffmpeg_location"] = FFMPEG_LOCATION

    try:
        with YoutubeDL(options) as ydl:
            ydl.download([url])
    except DownloadError as error:
        shutil.rmtree(download_dir, ignore_errors=True)
        message, status = friendly_error(error)
        if "ffmpeg" in str(error).lower():
            message = missing_ffmpeg_message()
        return jsonify({"error": message}), status
    except Exception:
        shutil.rmtree(download_dir, ignore_errors=True)
        return jsonify({"error": "Could not create the download file."}), 500

    final_path = final_download_path(download_dir)
    if not final_path:
        shutil.rmtree(download_dir, ignore_errors=True)
        return jsonify({"error": "The download finished, but no output file was created."}), 500

    response = send_file(final_path, as_attachment=True, download_name=download_name)
    response.call_on_close(lambda: shutil.rmtree(download_dir, ignore_errors=True))
    return response


if __name__ == "__main__":
    app.run(debug=True, use_reloader=False)

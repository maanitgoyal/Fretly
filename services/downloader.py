"""
downloader.py: Audio acquisition layer.

Handles two input paths:
  1. YouTube (or any yt-dlp-supported) URL  → downloads best audio, converts to WAV
  2. Direct file upload (MP3 / WAV)         → saves to temp dir, normalises to WAV
"""

import os
import uuid
import shutil
import asyncio
import aiofiles

import yt_dlp

UPLOAD_DIR = "/tmp/fretly/uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

SUPPORTED_MIME = {"audio/mpeg", "audio/wav", "audio/x-wav", "audio/mp3"}
MAX_FILE_SIZE_MB = 50


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def download_audio(url: str) -> dict:
    """
    Download audio from a YouTube URL using yt-dlp.

    Returns:
        {
            "file_path": str,       # absolute path to downloaded WAV
            "title": str,           # video/track title
            "duration": float,      # duration in seconds
            "thumbnail": str | None
        }
    Raises:
        ValueError  – URL is not downloadable / private / unavailable
        RuntimeError – yt-dlp subprocess failed
    """
    job_id = uuid.uuid4().hex
    output_dir = os.path.join(UPLOAD_DIR, job_id)
    os.makedirs(output_dir, exist_ok=True)
    output_template = os.path.join(output_dir, "audio.%(ext)s")

    ydl_opts = {
        # Best audio quality with explicit fallback chain (YouTube changes formats often)
        "format": "bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio/best",
        "outtmpl": output_template,
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "wav",
                "preferredquality": "0",  # lossless
            }
        ],
        # Only download the single video even if a playlist/radio URL is passed
        "noplaylist": True,
        # Silence yt-dlp console spam
        "quiet": True,
        "no_warnings": True,
    }

    loop = asyncio.get_event_loop()
    meta: dict = {}

    def _download():
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            return {
                "title": info.get("title", "Unknown"),
                "duration": info.get("duration", 0),
                "thumbnail": info.get("thumbnail"),
            }

    try:
        meta = await loop.run_in_executor(None, _download)
    except yt_dlp.utils.DownloadError as exc:
        shutil.rmtree(output_dir, ignore_errors=True)
        raise ValueError(f"Could not download audio: {exc}") from exc

    wav_path = os.path.join(output_dir, "audio.wav")
    if not os.path.exists(wav_path):
        # Fallback: look for any audio file yt-dlp produced
        for fname in os.listdir(output_dir):
            if fname.endswith((".wav", ".mp3", ".m4a", ".webm")):
                wav_path = os.path.join(output_dir, fname)
                break
        else:
            raise RuntimeError("yt-dlp did not produce an output file.")

    return {
        "file_path": wav_path,
        "title": meta.get("title", "Unknown"),
        "duration": meta.get("duration", 0),
        "thumbnail": meta.get("thumbnail"),
    }


async def save_uploaded_file(file, filename: str, content_type: str) -> dict:
    """
    Persist an uploaded SpooledTemporaryFile to disk.

    Args:
        file          – file-like object from FastAPI UploadFile
        filename      – original filename from the client
        content_type  – MIME type from the upload

    Returns:
        {
            "file_path": str,
            "title": str,
            "duration": float  # populated later by separator
        }
    Raises:
        ValueError – unsupported MIME type or file too large
    """
    if content_type not in SUPPORTED_MIME:
        # Be lenient and also accept if filename ends with known extension
        ext = os.path.splitext(filename)[-1].lower()
        if ext not in (".mp3", ".wav"):
            raise ValueError(
                f"Unsupported file type '{content_type}'. Upload MP3 or WAV."
            )

    job_id = uuid.uuid4().hex
    output_dir = os.path.join(UPLOAD_DIR, job_id)
    os.makedirs(output_dir, exist_ok=True)

    ext = os.path.splitext(filename)[-1].lower() or ".wav"
    dest_path = os.path.join(output_dir, f"audio{ext}")

    size = 0
    async with aiofiles.open(dest_path, "wb") as out:
        while chunk := await file.read(1024 * 1024):  # 1 MB chunks
            size += len(chunk)
            if size > MAX_FILE_SIZE_MB * 1024 * 1024:
                raise ValueError(f"File exceeds {MAX_FILE_SIZE_MB} MB limit.")
            await out.write(chunk)

    title = os.path.splitext(filename)[0]
    return {
        "file_path": dest_path,
        "title": title,
        "duration": 0,  # filled by separator after loading
    }

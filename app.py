"""
app.py: Fretly FastAPI backend.

Job lifecycle:
  upload / extract-url  →  separate  →  transcribe  →  analyze  →  export

All long-running operations (separation, transcription) run as FastAPI
BackgroundTasks so the HTTP response returns immediately with a job_id.
The client polls GET /api/job/{job_id} to track progress.

Endpoints:
  POST /api/upload          – upload MP3 / WAV file
  POST /api/extract-url     – submit YouTube URL
  POST /api/separate/{job_id}   – run Spleeter on uploaded audio
  POST /api/transcribe/{job_id} – run Basic Pitch on a chosen stem
  POST /api/analyze/{job_id}    – run Gemini analysis on transcription
  POST /api/export/{job_id}     – generate PDF / text export
  GET  /api/job/{job_id}        – poll job status + results
  GET  /health                  – liveness probe
"""

import os
import uuid
import asyncio
from typing import Literal
from datetime import datetime

from fastapi import FastAPI, UploadFile, File, BackgroundTasks, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, HttpUrl
from dotenv import load_dotenv

from services.downloader import download_audio, save_uploaded_file
from services.separator import separate_stems
from services.transcriber import transcribe_stem
from services.analyzer import analyze_with_gemini
from export import generate_pdf, generate_text_chart

load_dotenv()

app = FastAPI(
    title="Fretly API",
    description="AI-powered guitar transcription service",
    version="1.0.0",
)


@app.on_event("startup")
async def _prewarm_model():
    """Download + cache the Demucs model at startup so the first job isn't slow."""
    import asyncio
    loop = asyncio.get_event_loop()
    def _load():
        try:
            from demucs.pretrained import get_model
            get_model("mdx_q")
            print("[startup] Demucs mdx_q model ready.")
        except Exception as exc:
            print(f"[startup] Model pre-warm failed (will retry on first job): {exc}")
    loop.run_in_executor(None, _load)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten in production to your Vercel domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# In-memory job store
# Job schema:
# {
#   "id":        str,
#   "status":    "pending" | "downloading" | "separating" | "transcribing"
#                          | "analyzing"   | "complete"   | "failed",
#   "error":     str | None,
#   "created_at": str,
#   "audio":     { file_path, title, duration, thumbnail },
#   "stems":     { duration, stems: { vocals, drums, bass, guitar } },
#   "transcription": { midi_url, ascii_tab, note_events, chord_times },
#   "analysis":  { key, difficulty, chord_labels, practice_tips, ... },
#   "chosen_stem": str | None,
# }
# ---------------------------------------------------------------------------
_jobs: dict[str, dict] = {}
_jobs_lock = asyncio.Lock()


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------

class UrlRequest(BaseModel):
    url: HttpUrl

class TranscribeRequest(BaseModel):
    stem: Literal["vocals", "drums", "bass", "guitar"] = "guitar"

class ExportRequest(BaseModel):
    format: Literal["pdf", "text", "midi"] = "pdf"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _new_job() -> dict:
    job_id = uuid.uuid4().hex
    job = {
        "id": job_id,
        "status": "pending",
        "error": None,
        "created_at": datetime.utcnow().isoformat(),
        "audio": None,
        "stems": None,
        "transcription": None,
        "analysis": None,
        "chosen_stem": None,
        "progress": 0.0,
        "progress_label": "",
    }
    _jobs[job_id] = job
    return job


def _progress_fn(job_id: str):
    """Return a sync callback (safe to call from thread pool) that updates progress."""
    def _set(pct: float, label: str = ""):
        job = _jobs.get(job_id)
        if job:
            job["progress"] = round(pct, 1)
            job["progress_label"] = label
    return _set


def _get_job(job_id: str) -> dict:
    job = _jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    return job


async def _set_status(job_id: str, status: str, **kwargs):
    async with _jobs_lock:
        job = _jobs[job_id]
        job["status"] = status
        job.update(kwargs)


# ---------------------------------------------------------------------------
# Background task functions
# ---------------------------------------------------------------------------

async def _bg_download(job_id: str, url: str):
    await _set_status(job_id, "downloading")
    try:
        audio_info = await download_audio(url)
        await _set_status(job_id, "pending", audio=audio_info)
    except Exception as exc:
        await _set_status(job_id, "failed", error=str(exc))


async def _bg_separate(job_id: str):
    job = _jobs[job_id]
    audio_path = job["audio"]["file_path"]
    await _set_status(job_id, "separating", progress=0.0, progress_label="Starting…")
    try:
        stem_result = await separate_stems(audio_path, job_id, _progress_fn(job_id))
        await _set_status(job_id, "pending", stems=stem_result, progress=0.0, progress_label="")
    except Exception as exc:
        await _set_status(job_id, "failed", error=str(exc))


async def _bg_transcribe(job_id: str, stem: str):
    job = _jobs[job_id]
    stem_url = job["stems"]["stems"][stem]["url"]

    # Basic Pitch needs a local file. We rely on the path still being on disk
    # (Cloudinary URL is for the frontend; we kept the local path in stems dict)
    stem_path = job["stems"]["stems"][stem].get("local_path")
    if not stem_path or not os.path.exists(stem_path):
        await _set_status(job_id, "failed", error=f"Stem file not found for '{stem}'.")
        return

    await _set_status(job_id, "transcribing", chosen_stem=stem, progress=0.0, progress_label="Loading audio…")
    try:
        transcription = await transcribe_stem(stem_path, job_id, _progress_fn(job_id))
        await _set_status(job_id, "pending", transcription=transcription, progress=0.0, progress_label="")
    except Exception as exc:
        await _set_status(job_id, "failed", error=str(exc))


async def _bg_analyze(job_id: str):
    job = _jobs[job_id]
    if not job.get("transcription"):
        await _set_status(job_id, "failed", error="Transcribe the audio before analyzing.")
        return

    await _set_status(job_id, "analyzing")
    try:
        # Pass the stem's local path so the CNN can run directly on the audio
        chosen    = job.get("chosen_stem", "guitar")
        stem_path = (job.get("stems") or {}).get("stems", {}).get(chosen, {}).get("local_path")

        analysis = await analyze_with_gemini(
            chord_times=job["transcription"]["chord_times"],
            note_events=job["transcription"]["note_events"],
            title=job["audio"].get("title", "Unknown"),
            stem_path=stem_path,
            analyze_chords=(chosen == "guitar"),
        )
        await _set_status(job_id, "complete", analysis=analysis)
    except Exception as exc:
        await _set_status(job_id, "failed", error=str(exc))


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/health")
def health():
    return {"status": "ok", "jobs": len(_jobs)}


@app.post("/api/upload", status_code=202)
async def upload_file(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
):
    """Accept an MP3 or WAV upload and create a job."""
    job = _new_job()
    try:
        audio_info = await save_uploaded_file(file, file.filename, file.content_type)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    async with _jobs_lock:
        _jobs[job["id"]]["audio"] = audio_info

    return {"job_id": job["id"], "title": audio_info["title"]}


@app.post("/api/extract-url", status_code=202)
async def extract_url(payload: UrlRequest, background_tasks: BackgroundTasks):
    """Start a background download from a YouTube (or yt-dlp-compatible) URL."""
    job = _new_job()
    background_tasks.add_task(_bg_download, job["id"], str(payload.url))
    return {"job_id": job["id"], "message": "Download started."}


@app.post("/api/separate/{job_id}", status_code=202)
async def separate(job_id: str, background_tasks: BackgroundTasks):
    """Run Spleeter 4-stem separation on the job's audio."""
    job = _get_job(job_id)
    if not job.get("audio"):
        raise HTTPException(status_code=400, detail="Audio not ready. Wait for download.")
    if job["status"] in ("separating", "transcribing", "analyzing"):
        raise HTTPException(status_code=409, detail=f"Job is already '{job['status']}'.")
    background_tasks.add_task(_bg_separate, job_id)
    return {"job_id": job_id, "message": "Separation started."}


@app.post("/api/transcribe/{job_id}", status_code=202)
async def transcribe(job_id: str, payload: TranscribeRequest, background_tasks: BackgroundTasks):
    """
    Run Basic Pitch on a chosen stem (vocals | drums | bass | guitar).
    Separation must be complete first.
    """
    job = _get_job(job_id)
    if not job.get("stems"):
        raise HTTPException(status_code=400, detail="Run /separate first.")
    if payload.stem not in job["stems"]["stems"]:
        raise HTTPException(status_code=400, detail=f"Stem '{payload.stem}' not available.")
    background_tasks.add_task(_bg_transcribe, job_id, payload.stem)
    return {"job_id": job_id, "stem": payload.stem, "message": "Transcription started."}


@app.post("/api/analyze/{job_id}", status_code=202)
async def analyze(job_id: str, background_tasks: BackgroundTasks):
    """Run Gemini analysis on the transcription. Transcription must be complete."""
    job = _get_job(job_id)
    if not job.get("transcription"):
        raise HTTPException(status_code=400, detail="Run /transcribe first.")
    background_tasks.add_task(_bg_analyze, job_id)
    return {"job_id": job_id, "message": "Analysis started."}


@app.post("/api/export/{job_id}")
async def export(job_id: str, payload: ExportRequest):
    """Export the transcription as PDF, plain-text chord chart, or MIDI."""
    job = _get_job(job_id)

    if payload.format == "midi":
        midi_url = (job.get("transcription") or {}).get("midi_url")
        if not midi_url:
            raise HTTPException(status_code=400, detail="No MIDI available. Transcribe first.")
        return {"midi_url": midi_url}

    if not job.get("transcription"):
        raise HTTPException(status_code=400, detail="Transcription not available.")

    title = (job.get("audio") or {}).get("title", "Fretly Export")
    tab   = job["transcription"]["ascii_tab"]
    analysis = job.get("analysis") or {}

    if payload.format == "pdf":
        path = generate_pdf(title, tab, analysis, job_id)
        return FileResponse(path, media_type="application/pdf", filename=f"{title}.pdf")

    if payload.format == "text":
        path = generate_text_chart(title, tab, analysis, job_id)
        return FileResponse(path, media_type="text/plain", filename=f"{title}.txt")

    raise HTTPException(status_code=400, detail="Unknown export format.")


@app.get("/api/job/{job_id}")
def get_job(job_id: str):
    """Poll job status. Returns the full job object once complete."""
    job = _get_job(job_id)
    # Don't expose raw file paths to the client
    safe = {k: v for k, v in job.items() if k != "audio" or v is None}
    if job.get("audio"):
        safe["audio"] = {
            k: v for k, v in job["audio"].items() if k != "file_path"
        }
    return safe

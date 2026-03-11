"""
separator.py: Demucs 4-stem audio separation + Cloudinary upload.

Demucs (Meta Research, htdemucs model) separates audio into:
  - drums   (percussion)
  - bass    (bass guitar / low-end)
  - other   (guitar, keys, synths, labelled "guitar" in our UI)
  - vocals  (singing / lead voice)

Advantages over Spleeter: Python 3.12 compatible, better separation quality,
actively maintained.  First run downloads ~83 MB model weights (cached after that).

Each stem is uploaded to Cloudinary and a preview waveform peak array
is returned so the frontend can render a lightweight waveform without
loading the full audio.
"""

import os
import asyncio
import librosa
import numpy as np
import cloudinary
import cloudinary.uploader
from dotenv import load_dotenv

load_dotenv()

STEMS_DIR = "/tmp/fretly/stems"
os.makedirs(STEMS_DIR, exist_ok=True)

cloudinary.config(
    cloud_name=os.getenv("CLOUDINARY_CLOUD_NAME"),
    api_key=os.getenv("CLOUDINARY_API_KEY"),
    api_secret=os.getenv("CLOUDINARY_API_SECRET"),
    secure=True,
)

# Demucs htdemucs stem names → UI labels
STEM_LABEL_MAP = {
    "vocals": "vocals",
    "drums":  "drums",
    "bass":   "bass",
    "other":  "guitar",   # guitar, keys, synths
}

WAVEFORM_POINTS = 200


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def separate_stems(audio_path: str, job_id: str, progress_fn=None) -> dict:
    """
    Run Demucs 4-stem separation on *audio_path*, upload each stem to
    Cloudinary, and return metadata for all four stems.

    Returns:
        {
            "duration": float,
            "stems": {
                "vocals":  { "url": str, "local_path": str, "waveform": [float, ...] },
                "drums":   { ... },
                "bass":    { ... },
                "guitar":  { ... },
            }
        }
    """
    loop = asyncio.get_event_loop()

    prog = progress_fn or (lambda p, l="": None)

    # Separation is CPU-heavy, so run it in a thread pool to avoid blocking uvicorn
    stem_paths = await loop.run_in_executor(None, _run_demucs, audio_path, job_id, prog)

    prog(88, "Uploading stems…")

    # Get source duration
    y, sr = await loop.run_in_executor(None, lambda: librosa.load(audio_path, sr=None))
    duration = librosa.get_duration(y=y, sr=sr)

    # Upload stems and compute waveforms in parallel
    upload_tasks = [
        loop.run_in_executor(None, _process_stem, label, path)
        for label, path in stem_paths.items()
    ]
    results = await asyncio.gather(*upload_tasks)
    prog(100, "Done")

    stems = {}
    for label, result in zip(stem_paths.keys(), results):
        ui_label = STEM_LABEL_MAP.get(label, label)
        stems[ui_label] = result

    return {"duration": duration, "stems": stems}


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _run_demucs(audio_path: str, job_id: str, prog=None) -> dict:
    """
    Run Demucs htdemucs model synchronously.
    Uses soundfile for I/O to avoid torchaudio's torchcodec dependency on Windows.

    Returns: { "drums": path, "bass": path, "other": path, "vocals": path }
    """
    import torch
    import soundfile as sf
    from demucs.pretrained import get_model
    from demucs.apply import apply_model

    _p = prog or (lambda p, l="": None)

    output_dir = os.path.join(STEMS_DIR, job_id)
    os.makedirs(output_dir, exist_ok=True)

    _p(5, "Downloading model weights (first run only)…")
    model = get_model("mdx_q")
    model.eval()
    _p(15, "Model loaded")

    # Load with soundfile to avoid torchaudio/torchcodec DLL issues on Windows
    # Cap at 90s to match transcription limit and keep separation fast
    MAX_SAMPLES = int(44100 * 90)
    audio_data, sr = sf.read(audio_path, always_2d=True)   # (samples, channels)
    if audio_data.shape[0] > MAX_SAMPLES:
        audio_data = audio_data[:MAX_SAMPLES]
    wav = torch.from_numpy(audio_data.T).float()            # (channels, samples)
    _p(20, "Separating stems…")

    # Resample if needed (htdemucs expects 44100 Hz)
    if sr != model.samplerate:
        wav = torch.from_numpy(
            librosa.resample(wav.numpy(), orig_sr=sr, target_sr=model.samplerate)
        )

    # Ensure stereo
    if wav.shape[0] == 1:
        wav = wav.repeat(2, 1)
    elif wav.shape[0] > 2:
        wav = wav[:2]

    # Normalise
    ref = wav.mean(0)
    wav = (wav - ref.mean()) / ref.std().clamp(min=1e-8)

    # Run the model (no GPU needed for local dev or HF Spaces CPU tier)
    with torch.no_grad():
        sources = apply_model(
            model,
            wav.unsqueeze(0),
            device="cpu",
            shifts=0,
            split=True,
            overlap=0.25,
            progress=False,
        )

    sources = sources * ref.std() + ref.mean()  # denormalise
    # sources shape: (1, num_stems, channels, time)
    _p(85, "Saving stems…")

    stem_paths = {}
    for i, name in enumerate(model.sources):  # ['drums', 'bass', 'other', 'vocals']
        stem_audio = sources[0, i].numpy().T   # (samples, channels)
        path = os.path.join(output_dir, f"{name}.wav")
        sf.write(path, stem_audio, model.samplerate)
        stem_paths[name] = path

    return stem_paths


def _process_stem(label: str, path: str) -> dict:
    """Upload one stem to Cloudinary and compute its waveform peaks."""
    upload_result = cloudinary.uploader.upload(
        path,
        resource_type="video",   # Cloudinary uses "video" for audio files
        folder="fretly/stems",
        public_id=f"{label}_{os.path.basename(os.path.dirname(path))}",
    )
    url = upload_result["secure_url"]
    waveform = _compute_waveform_peaks(path)
    # Keep local_path so the transcriber can access the file without re-downloading
    return {"url": url, "local_path": path, "waveform": waveform}


def _compute_waveform_peaks(audio_path: str) -> list:
    """
    Return a list of WAVEFORM_POINTS RMS amplitude values (0.0–1.0).
    Used by the frontend to render a lightweight waveform preview.
    """
    y, _ = librosa.load(audio_path, mono=True)
    frames = np.array_split(y, WAVEFORM_POINTS)
    peaks = [float(np.sqrt(np.mean(frame ** 2))) for frame in frames]

    max_val = max(peaks) or 1.0
    return [round(p / max_val, 4) for p in peaks]

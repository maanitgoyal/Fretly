"""
dataset.py: McGill Billboard dataset loader + chroma feature extraction.

Dataset layout expected on disk (after downloading from DDMAL):
  billboard/
    audio/
      0001/  audio_mono.wav   (or .mp3)
      0002/  ...
    annotations/
      0001/  full.lab
      0002/  ...

Download instructions:
  https://ddmal.music.mcgill.ca/research/The_McGill_Billboard_Project_(Chord_Analysis_Dataset)/

Each .lab file is MIREX format:
  <start_sec>  <end_sec>  <chord_label>
  e.g.  0.000  2.785  N
        2.785  6.170  C:maj
        6.170  9.550  G:maj

We:
  1. Load audio → chroma_cqt (12 × T)
  2. Slide a window of WINDOW_FRAMES over the chroma
  3. Label each window with the chord at its centre frame
  4. Map the raw MIREX chord label → our 25-class vocabulary
"""

import os
import re
import numpy as np
import librosa
import torch
from torch.utils.data import Dataset

from .model import CHORD_TO_IDX, N_CLASSES

# ---------------------------------------------------------------------------
# Feature / window constants  (must match predict.py and model.py)
# ---------------------------------------------------------------------------
SAMPLE_RATE   = 22050
HOP_LENGTH    = 512       # ~23 ms per frame
N_CHROMA      = 12
WINDOW_FRAMES = 43        # ~1 second context window
STRIDE_FRAMES = 10        # stride between windows during training


# ---------------------------------------------------------------------------
# Public dataset class
# ---------------------------------------------------------------------------

class BillboardDataset(Dataset):
    """
    PyTorch Dataset that yields (chroma_window, chord_label_idx) pairs
    extracted from the McGill Billboard corpus.

    Args:
        root_dir  – path to the billboard/ folder
        split     – "train" | "val" | "test"  (80 / 10 / 10 split by song id)
        augment   – if True, apply random pitch-shift augmentation at load time
    """

    def __init__(self, root_dir: str, split: str = "train", augment: bool = False):
        self.root_dir = root_dir
        self.augment  = augment and (split == "train")
        self.samples: list[tuple[np.ndarray, int]] = []

        song_ids = _get_song_ids(root_dir)
        split_ids = _split_ids(song_ids, split)

        print(f"[BillboardDataset] {split}: {len(split_ids)} songs")
        for sid in split_ids:
            try:
                self._load_song(sid)
            except Exception as exc:
                print(f"  ⚠  Skipping {sid}: {exc}")

        print(f"  → {len(self.samples)} windows total")

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, idx: int):
        chroma_win, label_idx = self.samples[idx]

        if self.augment:
            chroma_win = _pitch_shift_chroma(chroma_win)

        # Shape: (1, 12, WINDOW_FRAMES) -- channel-first for Conv2d
        tensor = torch.tensor(chroma_win[np.newaxis], dtype=torch.float32)
        return tensor, label_idx

    # ------------------------------------------------------------------
    def _load_song(self, song_id: str):
        audio_path = _find_audio(self.root_dir, song_id)
        lab_path   = os.path.join(self.root_dir, "annotations", song_id, "full.lab")

        if not os.path.exists(lab_path):
            raise FileNotFoundError(f"Missing annotation: {lab_path}")

        # Load + extract chroma (cached as .npy alongside audio for speed)
        chroma, sr = _load_chroma(audio_path)

        # Parse annotation → frame-level label array
        labels = _parse_lab(lab_path, n_frames=chroma.shape[1], sr=sr)

        # Slide windows
        for start in range(0, chroma.shape[1] - WINDOW_FRAMES, STRIDE_FRAMES):
            end    = start + WINDOW_FRAMES
            window = chroma[:, start:end]          # (12, WINDOW_FRAMES)
            centre = start + WINDOW_FRAMES // 2
            label  = labels[centre]
            if label < 0:
                continue  # skipped / ambiguous frame
            self.samples.append((window.astype(np.float32), label))


# ---------------------------------------------------------------------------
# Feature extraction
# ---------------------------------------------------------------------------

def _load_chroma(audio_path: str) -> tuple[np.ndarray, int]:
    """
    Load audio and compute chroma_cqt (12 × T).
    Caches result as <audio_path>.chroma.npy to avoid recomputing.
    """
    cache_path = audio_path + ".chroma.npy"
    if os.path.exists(cache_path):
        return np.load(cache_path), SAMPLE_RATE

    y, sr = librosa.load(audio_path, sr=SAMPLE_RATE, mono=True)
    chroma = librosa.feature.chroma_cqt(
        y=y, sr=sr, hop_length=HOP_LENGTH, n_chroma=N_CHROMA
    )
    np.save(cache_path, chroma)
    return chroma, sr


def extract_chroma_from_array(y: np.ndarray, sr: int = SAMPLE_RATE) -> np.ndarray:
    """Extract chroma_cqt from a raw audio array (used by predict.py)."""
    if sr != SAMPLE_RATE:
        y = librosa.resample(y, orig_sr=sr, target_sr=SAMPLE_RATE)
    return librosa.feature.chroma_cqt(
        y=y, sr=SAMPLE_RATE, hop_length=HOP_LENGTH, n_chroma=N_CHROMA
    )


# ---------------------------------------------------------------------------
# Annotation parsing
# ---------------------------------------------------------------------------

def _parse_lab(lab_path: str, n_frames: int, sr: int) -> np.ndarray:
    """
    Parse a MIREX .lab file into a per-frame label array of length n_frames.
    Unlabelled frames get -1.
    """
    labels = np.full(n_frames, -1, dtype=np.int64)
    frames_per_sec = sr / HOP_LENGTH

    with open(lab_path, "r") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) < 3:
                continue
            try:
                start_sec = float(parts[0])
                end_sec   = float(parts[1])
                raw_chord = parts[2]
            except ValueError:
                continue

            chord_idx = _mirex_to_idx(raw_chord)
            start_frame = int(start_sec * frames_per_sec)
            end_frame   = min(int(end_sec  * frames_per_sec), n_frames)
            labels[start_frame:end_frame] = chord_idx

    return labels


def _mirex_to_idx(raw: str) -> int:
    """
    Map a MIREX chord string to our 25-class vocabulary index.

    Mapping strategy:
      N, X, *                       → 0 (no-chord / unknown)
      <root>:maj / sus2 / sus4 / 6  → <root>:maj
      <root>:min / m7 / hdim7 / dim → <root>:min
      <root>:7 / maj7 / 9 / ...     → <root>:maj  (dominant treated as major)
      Enharmonic normalisation: Db→C#, Eb→Eb, etc.
    """
    if raw in ("N", "X", "") or raw.startswith("*"):
        return 0  # no-chord

    # Split at ':'
    if ":" in raw:
        root, quality = raw.split(":", 1)
    else:
        root, quality = raw, "maj"

    root = _normalise_root(root)
    quality_lower = quality.lower()

    if any(q in quality_lower for q in ("min", "hdim", "dim")):
        quality_clean = "min"
    else:
        quality_clean = "maj"

    chord_name = f"{root}:{quality_clean}"
    return CHORD_TO_IDX.get(chord_name, 0)


_ENHARMONIC = {
    "Db": "C#", "D#": "Eb", "Gb": "F#", "G#": "Ab", "A#": "Bb",
    "Cb": "B",  "E#": "F",  "Fb": "E",  "B#": "C",
}

def _normalise_root(root: str) -> str:
    return _ENHARMONIC.get(root, root)


# ---------------------------------------------------------------------------
# Train / val / test split helpers
# ---------------------------------------------------------------------------

def _get_song_ids(root_dir: str) -> list[str]:
    audio_dir = os.path.join(root_dir, "audio")
    if not os.path.isdir(audio_dir):
        raise FileNotFoundError(f"Expected {audio_dir}, check your root_dir.")
    return sorted(d for d in os.listdir(audio_dir) if os.path.isdir(os.path.join(audio_dir, d)))


def _split_ids(ids: list[str], split: str) -> list[str]:
    n = len(ids)
    train_end = int(n * 0.80)
    val_end   = int(n * 0.90)
    if split == "train":
        return ids[:train_end]
    elif split == "val":
        return ids[train_end:val_end]
    elif split == "test":
        return ids[val_end:]
    raise ValueError(f"split must be 'train', 'val', or 'test', got '{split}'")


def _find_audio(root_dir: str, song_id: str) -> str:
    audio_dir = os.path.join(root_dir, "audio", song_id)
    for ext in (".wav", ".mp3", ".flac", ".m4a"):
        for fname in os.listdir(audio_dir):
            if fname.endswith(ext):
                return os.path.join(audio_dir, fname)
    raise FileNotFoundError(f"No audio file found in {audio_dir}")


# ---------------------------------------------------------------------------
# Pitch-shift augmentation on chroma
# ---------------------------------------------------------------------------

def _pitch_shift_chroma(chroma: np.ndarray) -> np.ndarray:
    """
    Randomly shift chroma by ±5 semitones (cyclic roll).
    This augments the dataset with all keys.
    """
    shift = np.random.randint(-5, 6)  # -5 to +5
    return np.roll(chroma, shift, axis=0)

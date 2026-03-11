"""
predict.py: ChordCNN inference wrapper.

Used by services/analyzer.py at runtime on Hugging Face Spaces.

Usage:
    predictor = ChordPredictor("path/to/best.pt")
    results = predictor.predict_file("stem.wav")
    # → [{"time": 0.0, "chord": "C:maj", "confidence": 0.92}, ...]
"""

import os
import numpy as np
import librosa
import torch

from .model import ChordCNN, IDX_TO_CHORD, N_CLASSES, load_model
from .dataset import (
    SAMPLE_RATE, HOP_LENGTH, N_CHROMA, WINDOW_FRAMES,
    extract_chroma_from_array,
)

# How many frames to advance between predictions (smaller = finer timeline)
INFERENCE_STRIDE = 5   # ~0.12 s at 22050 Hz / 512 hop


class ChordPredictor:
    """
    Wraps ChordCNN for inference on audio files.

    Args:
        checkpoint_path – path to best.pt produced by train.py
        device          – "cpu" or "cuda"
    """

    def __init__(self, checkpoint_path: str, device: str = "cpu"):
        if not os.path.exists(checkpoint_path):
            raise FileNotFoundError(f"Checkpoint not found: {checkpoint_path}")
        self.device = device
        self.model  = load_model(checkpoint_path, device)

    # ------------------------------------------------------------------
    # Public
    # ------------------------------------------------------------------

    def predict_file(self, audio_path: str) -> list[dict]:
        """
        Run chord recognition on an audio file.

        Returns a list of chord events in chronological order:
            [
                {"time": 0.00, "end_time": 0.58, "chord": "C:maj",  "confidence": 0.94},
                {"time": 0.58, "end_time": 1.16, "chord": "G:maj",  "confidence": 0.87},
                ...
            ]
        Consecutive identical chords are merged into a single event.
        """
        y, sr = librosa.load(audio_path, sr=SAMPLE_RATE, mono=True)
        return self.predict_array(y, sr)

    def predict_array(self, y: np.ndarray, sr: int = SAMPLE_RATE) -> list[dict]:
        """Run chord recognition on a raw audio array."""
        chroma  = extract_chroma_from_array(y, sr)  # (12, T)
        windows = _extract_windows(chroma)           # (N, 1, 12, WINDOW_FRAMES)

        if windows.shape[0] == 0:
            return []

        probs = self._batch_predict(windows)         # (N, 25)
        return _probs_to_timeline(probs)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _batch_predict(self, windows: np.ndarray) -> np.ndarray:
        """Run the CNN on batched windows, return probability arrays."""
        tensor = torch.tensor(windows, dtype=torch.float32).to(self.device)
        with torch.no_grad():
            log_probs = self.model(tensor)
        return torch.exp(log_probs).cpu().numpy()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _extract_windows(chroma: np.ndarray) -> np.ndarray:
    """
    Slide a window over the chroma matrix.

    Input : chroma  (12, T)
    Output: windows (N, 1, 12, WINDOW_FRAMES)
    """
    T = chroma.shape[1]
    if T < WINDOW_FRAMES:
        # Pad if audio is very short
        chroma = np.pad(chroma, ((0, 0), (0, WINDOW_FRAMES - T)))
        T = WINDOW_FRAMES

    starts = list(range(0, T - WINDOW_FRAMES + 1, INFERENCE_STRIDE))
    windows = np.stack(
        [chroma[:, s:s + WINDOW_FRAMES] for s in starts], axis=0
    )
    return windows[:, np.newaxis, :, :]  # add channel dim


def _probs_to_timeline(probs: np.ndarray) -> list[dict]:
    """
    Convert per-window probability arrays to a merged chord timeline.

    Each window covers WINDOW_FRAMES frames centred at the window midpoint.
    Time is in seconds.
    """
    seconds_per_frame  = HOP_LENGTH / SAMPLE_RATE
    seconds_per_window = INFERENCE_STRIDE * seconds_per_frame

    events = []
    prev_chord = None
    chunk_start = 0.0
    chunk_probs = []

    for i, prob in enumerate(probs):
        chord_idx  = int(np.argmax(prob))
        confidence = float(prob[chord_idx])
        chord_name = IDX_TO_CHORD[chord_idx]
        time       = i * seconds_per_window

        if chord_name != prev_chord:
            if prev_chord is not None:
                events.append({
                    "time":       round(chunk_start, 3),
                    "end_time":   round(time, 3),
                    "chord":      prev_chord,
                    "confidence": round(float(np.mean([p[np.argmax(p)] for p in chunk_probs])), 3),
                })
            prev_chord   = chord_name
            chunk_start  = time
            chunk_probs  = [prob]
        else:
            chunk_probs.append(prob)

    # Flush last event
    if prev_chord is not None:
        total_time = len(probs) * seconds_per_window
        events.append({
            "time":       round(chunk_start, 3),
            "end_time":   round(total_time, 3),
            "chord":      prev_chord,
            "confidence": round(float(np.mean([p[np.argmax(p)] for p in chunk_probs])), 3),
        })

    return events

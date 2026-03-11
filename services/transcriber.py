"""
transcriber.py: Librosa pyin transcription + guitar tab generation.

Pipeline:
  1. Onset detection + pyin pitch estimation → note list
  2. Build PrettyMIDI from note list
  3. Extract note events (pitch, start, end, velocity)
  4. Map each MIDI pitch to a guitar string + fret (standard EADGBE tuning)
  5. Format as ASCII tab and structured JSON note events
  6. Upload MIDI file to Cloudinary for export
"""

import os
import asyncio
import librosa
import cloudinary
import cloudinary.uploader
from dotenv import load_dotenv

load_dotenv()

MIDI_DIR = "/tmp/fretly/midi"
os.makedirs(MIDI_DIR, exist_ok=True)

# ---------------------------------------------------------------------------
# Guitar tuning constants (standard EADGBE, MIDI note numbers)
# ---------------------------------------------------------------------------
# String index 0 = lowest (thick E string), 5 = highest (thin e string)
OPEN_STRING_MIDI = [40, 45, 50, 55, 59, 64]  # E2 A2 D3 G3 B3 E4
STRING_NAMES     = ["E", "A", "D", "G", "B", "e"]
MAX_FRET = 20
TAB_MEASURES_PER_LINE = 4
BEATS_PER_MEASURE = 4
CELLS_PER_BEAT = 2  # 8th-note resolution in the ASCII display


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def transcribe_stem(stem_path: str, job_id: str, progress_fn=None) -> dict:
    """
    Run Basic Pitch on *stem_path* and return tabs + MIDI metadata.

    Args:
        stem_path – absolute path to a stem WAV file
        job_id    – used for naming output files

    Returns:
        {
            "midi_url":     str,          # Cloudinary URL of the MIDI file
            "ascii_tab":    str,          # printable 6-line guitar tab
            "note_events":  [ {...}, ... ],  # structured note data
            "chord_times":  [ {...}, ... ],  # chord snapshots per beat
        }
    """
    loop = asyncio.get_event_loop()

    prog = progress_fn or (lambda p, l="": None)
    midi_path, midi_data = await loop.run_in_executor(
        None, _run_pitch_detection, stem_path, job_id, prog
    )

    prog(90, "Building tabs…")
    note_events = _extract_note_events(midi_data)
    tab_result  = midi_to_guitar_tabs(note_events, midi_data.get_tempo_changes())
    prog(95, "Uploading MIDI…")
    midi_url    = await loop.run_in_executor(None, _upload_midi, midi_path)
    prog(100, "Done")

    return {
        "midi_url":    midi_url,
        "ascii_tab":   tab_result["ascii_tab"],
        "note_events": tab_result["note_events"],
        "chord_times": tab_result["chord_times"],
    }


def midi_to_guitar_tabs(note_events: list, tempo_changes: tuple) -> dict:
    """
    Convert a list of note events into ASCII guitar tabs and structured data.

    Args:
        note_events   – output of _extract_note_events()
        tempo_changes – (times, tempos) tuple from pretty_midi

    Returns:
        {
            "ascii_tab":   str,
            "note_events": list,   # with string/fret fields added
            "chord_times": list,   # { time, notes: [{string, fret, name}] }
        }
    """
    tempo = 120.0
    if tempo_changes and len(tempo_changes[1]) > 0:
        tempo = float(tempo_changes[1][0])

    seconds_per_beat = 60.0 / tempo
    seconds_per_cell = seconds_per_beat / CELLS_PER_BEAT

    # Assign each note event a string + fret
    positioned_events = []
    for ev in note_events:
        pos = _best_position(ev["midi_pitch"])
        if pos is None:
            continue  # out of guitar range, skip
        positioned_events.append({**ev, **pos})

    # Build chord snapshots (notes active at each beat boundary)
    total_duration = max((e["end"] for e in positioned_events), default=0)
    num_beats = max(1, int(total_duration / seconds_per_beat) + 1)
    chord_times = []
    for beat in range(num_beats):
        t = beat * seconds_per_beat
        active = [
            e for e in positioned_events
            if e["start"] <= t < e["end"]
        ]
        if active:
            chord_times.append({
                "time": round(t, 3),
                "beat": beat,
                "notes": [
                    {"string": e["string_idx"], "fret": e["fret"],
                     "string_name": e["string_name"]}
                    for e in active
                ],
            })

    ascii_tab = _render_ascii_tab(positioned_events, seconds_per_cell, total_duration)

    return {
        "ascii_tab":   ascii_tab,
        "note_events": positioned_events,
        "chord_times": chord_times,
    }


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _run_pitch_detection(stem_path: str, job_id: str, prog=None):
    """
    Librosa pyin pitch detection + onset detection → PrettyMIDI.

    Replaces basic-pitch which requires tensorflow<2.15 (incompatible with Python 3.12).
    Algorithm:
      1. Detect note onsets with librosa's onset detector
      2. For each onset segment, estimate pitch with pyin (probabilistic YIN)
      3. Build a PrettyMIDI object from the resulting notes
    """
    import numpy as np
    import pretty_midi

    _p = prog or (lambda p, l="": None)

    HOP = 512
    SR  = 22050
    MAX_DURATION = 90.0   # cap at 90s because pyin is O(n) per segment, full songs hang

    _p(5, "Loading audio…")
    y, sr = librosa.load(stem_path, sr=SR, mono=True, duration=MAX_DURATION)
    duration = librosa.get_duration(y=y, sr=sr)

    # Onset detection (backtrack=True aligns onsets to the true note start)
    _p(10, "Detecting onsets…")
    onset_frames = librosa.onset.onset_detect(
        y=y, sr=sr, hop_length=HOP, backtrack=True, units="frames"
    )
    onset_times = librosa.frames_to_time(onset_frames, sr=sr, hop_length=HOP)
    onset_times = np.append(onset_times, duration)   # end sentinel

    total_segments = max(len(onset_times) - 1, 1)
    notes = []
    for i in range(len(onset_times) - 1):
        # Update progress from 10% → 85% across all segments
        _p(10 + 75 * i / total_segments, f"Analysing note {i + 1} of {total_segments}…")
        start_t = float(onset_times[i])
        end_t   = float(onset_times[i + 1])

        if end_t - start_t < 0.04:   # skip segments shorter than 40 ms
            continue

        seg = y[int(start_t * sr) : min(int(end_t * sr), len(y))]
        if len(seg) < HOP * 2:
            continue

        # pyin: probabilistic YIN, best open-source monophonic pitch estimator
        f0, voiced, _ = librosa.pyin(
            seg,
            fmin=librosa.note_to_hz("E2"),   # MIDI 40, open low E
            fmax=librosa.note_to_hz("E6"),   # MIDI 88, well above guitar range
            sr=sr,
            hop_length=HOP,
        )

        voiced_f0 = f0[voiced & ~np.isnan(f0)]
        if len(voiced_f0) == 0:
            continue

        midi_pitch = int(round(librosa.hz_to_midi(float(np.median(voiced_f0)))))
        midi_pitch = max(0, min(127, midi_pitch))

        rms      = float(np.sqrt(np.mean(seg ** 2)))
        velocity = min(127, max(40, int(rms * 800)))

        notes.append(pretty_midi.Note(
            velocity=velocity, pitch=midi_pitch, start=start_t, end=end_t
        ))

    midi = pretty_midi.PrettyMIDI(initial_tempo=120.0)
    guitar = pretty_midi.Instrument(program=25)   # Acoustic Guitar (steel)
    guitar.notes = notes
    midi.instruments.append(guitar)

    midi_path = os.path.join(MIDI_DIR, f"{job_id}.mid")
    midi.write(midi_path)
    return midi_path, midi


def _extract_note_events(midi_data) -> list:
    """Flatten all MIDI instruments into a list of note dicts."""
    events = []
    for instrument in midi_data.instruments:
        if instrument.is_drum:
            continue
        for note in instrument.notes:
            events.append({
                "midi_pitch": note.pitch,
                "start":      round(note.start, 4),
                "end":        round(note.end, 4),
                "velocity":   note.velocity,
            })
    # Sort chronologically
    events.sort(key=lambda e: e["start"])
    return events


def _best_position(midi_pitch: int) -> dict | None:
    """
    Find the lowest-fret string position for a given MIDI pitch.

    Prefers lower frets (easier to play) and higher strings (avoids muddiness
    on bass strings for melody notes).  Returns None if out of guitar range.
    """
    candidates = []
    for idx, open_midi in enumerate(OPEN_STRING_MIDI):
        fret = midi_pitch - open_midi
        if 0 <= fret <= MAX_FRET:
            candidates.append({
                "string_idx":  idx,
                "string_name": STRING_NAMES[idx],
                "fret":        fret,
            })

    if not candidates:
        return None

    # Sort: lowest fret first, break ties by preferring higher strings (idx 5→0)
    candidates.sort(key=lambda c: (c["fret"], -c["string_idx"]))
    return candidates[0]


def _render_ascii_tab(events: list, seconds_per_cell: float, total_duration: float) -> str:
    """
    Render positioned note events as a standard 6-line ASCII guitar tab.

    Example output (one measure):
        e|---0---3---|
        B|---1---3---|
        G|---0---2---|
        D|---2---0---|
        A|---3---2---|
        E|-------3---|
    """
    if not events or seconds_per_cell <= 0:
        return _empty_tab()

    num_cells = max(4, int(total_duration / seconds_per_cell) + 1)

    # 6 strings × num_cells grid, initialised to "-"
    grid = [["-"] * num_cells for _ in range(6)]

    for ev in events:
        cell = int(ev["start"] / seconds_per_cell)
        if cell >= num_cells:
            continue
        s = ev["string_idx"]
        fret = str(ev["fret"])
        # Write fret number into grid (multi-digit frets need adjacent cells)
        for i, ch in enumerate(fret):
            if cell + i < num_cells:
                grid[s][cell + i] = ch

    # Chunk into lines of TAB_MEASURES_PER_LINE * CELLS_PER_BEAT * BEATS_PER_MEASURE cells
    cells_per_line = TAB_MEASURES_PER_LINE * BEATS_PER_MEASURE * CELLS_PER_BEAT
    lines = []
    for chunk_start in range(0, num_cells, cells_per_line):
        chunk_end = min(chunk_start + cells_per_line, num_cells)
        for s_idx in range(5, -1, -1):  # high-e first (standard tab display)
            name = STRING_NAMES[s_idx]
            row = "".join(grid[s_idx][chunk_start:chunk_end])
            lines.append(f"{name}|{row}|")
        lines.append("")  # blank line between systems

    return "\n".join(lines).strip()


def _empty_tab() -> str:
    return "\n".join(f"{name}|---|" for name in reversed(STRING_NAMES))


def _upload_midi(midi_path: str) -> str:
    result = cloudinary.uploader.upload(
        midi_path,
        resource_type="raw",
        folder="fretly/midi",
        public_id=os.path.basename(midi_path),
    )
    return result["secure_url"]

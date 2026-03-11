"""
analyzer.py: Music analysis, CNN chord recognition + Gemini AI insights.

Two-stage pipeline:
  1. ChordCNN (our trained model) → chord timeline with timestamps + confidence
  2. Gemini 1.5 Flash             → key detection, difficulty rating, practice tips
                                    (uses CNN chord timeline as context)

If CNN checkpoint is not present (e.g., before training), the system falls
back to Gemini-only analysis using the MIDI-derived chord snapshots.
"""

import os
import json
import asyncio
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
_GEMINI_MODEL = "gemini-1.5-flash"

# Path where train.py saves best.pt (copy here after Colab training)
CNN_CHECKPOINT = os.getenv("CNN_CHECKPOINT_PATH", "cnn/best.pt")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def analyze_with_gemini(
    chord_times: list,
    note_events: list,
    title: str = "Unknown track",
    stem_path: str | None = None,
    analyze_chords: bool = True,
) -> dict:
    """
    Full analysis pipeline: CNN chords → Gemini insights.

    Args:
        chord_times  – MIDI-derived chord snapshots from transcriber
        note_events  – raw MIDI note events (for pitch class / density stats)
        title        – track title for Gemini context
        stem_path    – local path to stem WAV; if given, CNN runs on it

    Returns:
        {
            "key":               str,
            "difficulty":        int,
            "difficulty_reason": str,
            "chord_labels":      [{time, end_time, chord, confidence, beat?}],
            "practice_tips":     [str, ...],
            "chord_source":      "cnn" | "gemini" | "midi",
        }
    """
    loop = asyncio.get_event_loop()

    # ── Stage 1: CNN chord recognition (guitar only, if model available) ──
    cnn_chords: list[dict] = []
    if analyze_chords and stem_path and os.path.exists(CNN_CHECKPOINT):
        try:
            cnn_chords = await loop.run_in_executor(None, _run_cnn, stem_path)
        except Exception as exc:
            print(f"[analyzer] CNN inference failed, falling back: {exc}")

    # ── Stage 2: Gemini analysis ───────────────────────────────────────────
    result = await loop.run_in_executor(
        None, _call_gemini, chord_times, note_events, title, cnn_chords, analyze_chords
    )

    # Attach chord source metadata
    if not analyze_chords:
        result["chord_labels"] = []
        result["chord_source"] = "none"
    elif cnn_chords:
        result["chord_labels"] = cnn_chords
        result["chord_source"] = "cnn"
    elif result.get("chord_labels"):
        result["chord_source"] = "gemini"
    else:
        result["chord_source"] = "midi"

    return result


# ---------------------------------------------------------------------------
# CNN inference
# ---------------------------------------------------------------------------

def _run_cnn(stem_path: str) -> list[dict]:
    """
    Load the ChordPredictor and run inference on the stem.
    Imported lazily so the heavy PyTorch load only happens when needed.
    """
    from cnn import ChordPredictor
    predictor = ChordPredictor(CNN_CHECKPOINT, device="cpu")
    return predictor.predict_file(stem_path)


# ---------------------------------------------------------------------------
# Gemini analysis
# ---------------------------------------------------------------------------

def _call_gemini(
    chord_times: list,
    note_events: list,
    title: str,
    cnn_chords: list[dict],
    analyze_chords: bool = True,
) -> dict:
    """Synchronous Gemini API call. Returns parsed analysis dict."""
    prompt = _build_prompt(chord_times, note_events, title, cnn_chords, analyze_chords)

    model = genai.GenerativeModel(_GEMINI_MODEL)
    response = model.generate_content(
        prompt,
        generation_config=genai.GenerationConfig(
            temperature=0.2,
            max_output_tokens=1024,
        ),
    )

    raw = response.text.strip()

    # Strip accidental markdown fences
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return _fallback_response(raw)

    # If no CNN, merge beat→time mapping for frontend
    if not cnn_chords:
        beat_to_time = {ct["beat"]: ct["time"] for ct in chord_times}
        for label in data.get("chord_labels", []):
            label["time"] = beat_to_time.get(label.get("beat"), 0)

    return data


def _build_prompt(
    chord_times: list,
    note_events: list,
    title: str,
    cnn_chords: list[dict],
    analyze_chords: bool = True,
) -> str:
    total_notes      = len(note_events)
    duration         = max((e["end"] for e in note_events), default=0)
    notes_per_second = round(total_notes / duration, 2) if duration > 0 else 0

    pitch_names      = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
    pitch_classes    = sorted({e["midi_pitch"] % 12 for e in note_events})
    pitch_class_names = [pitch_names[p] for p in pitch_classes]

    if analyze_chords:
        if cnn_chords:
            chord_context_lines = [
                f"  {c['chord']:10s}  {c['time']:.2f}s – {c['end_time']:.2f}s  "
                f"(confidence {c['confidence']:.2f})"
                for c in cnn_chords[:32]
            ]
            chord_context = "CNN CHORD TIMELINE (first 32 events):\n" + "\n".join(chord_context_lines)
        else:
            beat_lines = []
            for ct in chord_times[:32]:
                frets = [f"{n['string_name']}{n['fret']}" for n in ct["notes"]]
                beat_lines.append(f"  Beat {ct['beat']:3d}: {', '.join(frets)}")
            chord_context = "MIDI CHORD SNAPSHOTS (per beat):\n" + (
                "\n".join(beat_lines) if beat_lines else "  None detected."
            )
        chord_fields = '''"chord_labels": [\n    {{"beat": <int or null>, "chord_name": "<chord>", "time": <float>}},\n    ...\n  ],\n  '''
        chord_instruction = "Include up to 16 chord_labels spaced evenly across the song.\n"
    else:
        chord_context = ""
        chord_fields = ""
        chord_instruction = 'Set "chord_labels" to [].\n'

    return f"""You are an expert guitar teacher and music analyst.

Song: "{title}"
Duration: {round(duration, 1)}s  |  Notes: {total_notes}  |  Density: {notes_per_second} notes/s
Pitch classes: {", ".join(pitch_class_names)}

{chord_context}

Respond ONLY with a JSON object (no markdown) in this exact format:
{{
  "key": "<musical key, e.g. 'A minor' or 'G major'>",
  "difficulty": <integer 1-10>,
  "difficulty_reason": "<one sentence>",
  {chord_fields}"practice_tips": ["<tip1>", "<tip2>", "<tip3>"]
}}

{chord_instruction}Difficulty: 1-3=beginner, 4-6=intermediate, 7-9=advanced, 10=expert.
"""


def _fallback_response(raw: str) -> dict:
    return {
        "key": "Unknown",
        "difficulty": 5,
        "difficulty_reason": "Could not parse Gemini response.",
        "chord_labels": [],
        "practice_tips": [
            "Practice slowly with a metronome.",
            "Focus on clean chord transitions.",
            "Record yourself to track progress.",
        ],
        "raw_response": raw,
    }

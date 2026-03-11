# Fretly

> Drop a song, get guitar tabs. Powered by AI.

Fretly takes any audio file or YouTube link, separates the instruments with Demucs, runs pitch detection on whichever stem you care about, and spits out playable guitar tabs + chord analysis. Built as a portfolio project to explore audio ML, async Python backends, and full-stack deployment.

---

## What it does

1. **Upload or paste a YouTube URL** -- MP3, WAV, or any yt-dlp-supported link
2. **Demucs splits it** into four stems: vocals, drums, bass, guitar (the "other" stem)
3. **Pick a stem** -- hear each one in the waveform player before deciding
4. **Pitch detection runs** (librosa pyin) -- notes are mapped to EADGBE tuning
5. **Gemini AI analyses** the result -- key, difficulty rating, chord names, practice tips
6. **Export** as PDF, plain text, or MIDI

---

## Stack

| Layer | Tech |
|---|---|
| Frontend | React + Vite, Tailwind CSS, Zustand |
| Backend | FastAPI (Python), async job queue |
| Separation | Demucs `mdx_q` (Meta Research) |
| Transcription | librosa pyin + PrettyMIDI |
| AI Analysis | Gemini 1.5 Flash |
| Storage | Cloudinary (stems + MIDI) |
| Deploy | Vercel (frontend) + Hugging Face Spaces (backend) |

---

## How the pipeline works

```
Upload / YouTube URL
        |
        v
  [ downloader.py ]  -- yt-dlp or direct save
        |
        v
  [ separator.py  ]  -- Demucs mdx_q, 4 stems
        |              uploads each to Cloudinary
        v
  [ transcriber.py]  -- pyin pitch detection
        |              builds ASCII tab + MIDI
        v
  [ analyzer.py   ]  -- Gemini 1.5 Flash
        |              key, difficulty, chords, tips
        v
  [ export.py     ]  -- PDF / plain text / MIDI
```

All heavy operations run in FastAPI `BackgroundTasks` so the HTTP response comes back instantly. The frontend polls `GET /api/job/{id}` every 1.5 seconds and shows a live progress bar.

---

## Project structure

```
├── app.py                  FastAPI routes + job lifecycle
├── export.py               PDF (reportlab) and plain-text export
├── services/
│   ├── downloader.py       yt-dlp download + file upload handler
│   ├── separator.py        Demucs separation + Cloudinary upload
│   ├── transcriber.py      pyin pitch detection + ASCII tab builder
│   └── analyzer.py         Gemini API + CNN chord recognition
├── cnn/
│   ├── model.py            ChordCNN architecture (25-class)
│   ├── dataset.py          McGill Billboard loader + chroma features
│   ├── train.py            Colab training script
│   └── predict.py          Inference wrapper used at runtime
├── src/
│   ├── pages/
│   │   ├── LandingPage.jsx    Upload / YouTube URL input
│   │   ├── ProcessingPage.jsx Live progress during separation
│   │   ├── StemsPage.jsx      Pick a stem to transcribe
│   │   └── ResultsPage.jsx    Tabs, chords, analysis, export
│   ├── components/
│   │   ├── WaveformPlayer.jsx  Custom waveform + audio controls
│   │   ├── TabDisplay.jsx      Monospace ASCII tab renderer
│   │   ├── ChordTimeline.jsx   Scrollable chord strip synced to audio
│   │   ├── AnalysisPanel.jsx   Key, difficulty, tips
│   │   └── ExportButtons.jsx   PDF / text / MIDI download
│   ├── store/jobStore.js       Zustand store, syncs with backend polling
│   └── hooks/useJobPoller.js   Polls /api/job/:id until done
├── Dockerfile              HF Spaces Docker (port 7860, ffmpeg)
└── requirements.txt
```

---

## Running locally

### Backend

```bash
# 1. Create a virtual environment
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 2. Install Python deps
pip install -r requirements.txt

# 3. Add your API keys to .env
cp .env.example .env
# fill in CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY, CLOUDINARY_API_SECRET, GEMINI_API_KEY

# 4. Pre-download the Demucs model (only needed once, ~83 MB)
python -c "from demucs.pretrained import get_model; get_model('mdx_q'); print('done')"

# 5. Start the server
uvicorn app:app --host 0.0.0.0 --port 7860 --reload
```

### Frontend

```bash
npm install
npm run dev
```

The frontend expects the backend at `http://localhost:7860`. Change `VITE_API_URL` in `.env.local` if needed.

---

## Environment variables

```
CLOUDINARY_CLOUD_NAME=
CLOUDINARY_API_KEY=
CLOUDINARY_API_SECRET=
GEMINI_API_KEY=
```

---

## Training the chord CNN (optional)

The CNN is a lightweight 25-class classifier trained on the McGill Billboard dataset. It runs on the guitar stem to produce a timestamped chord timeline before Gemini adds context.

```bash
# In Google Colab (GPU):
python cnn/train.py \
  --data_dir /path/to/billboard \
  --epochs 50 \
  --save_dir ./checkpoints
```

After training, copy `checkpoints/best.pt` to `cnn/best.pt` and set `CNN_CHECKPOINT_PATH`. If the checkpoint is missing at runtime, the analyzer falls back to Gemini-only chord detection.

---

## What's coming

- [ ] Supabase integration for persistent job history
- [ ] Train and deploy the ChordCNN on McGill Billboard
- [ ] Polyphonic pitch detection (pyin is monophonic -- one note per frame)
- [ ] Better tab layout: hammer-ons, slides, bends notation
- [ ] User accounts + saved transcriptions

---

## Why I built this

I wanted a real project that touched audio ML, async backend design, and cloud deployment all at once -- something more interesting than another CRUD app. Guitar tab transcription is genuinely hard (ask any musician who has tried to tab a song by ear) and the existing free tools are pretty bad. Fretly is nowhere near perfect yet, but it's a solid foundation and a fun thing to keep improving.

---

## Tech decisions worth mentioning

- **Demucs over Spleeter**: Spleeter doesn't support Python 3.12. Demucs `mdx_q` is also faster on CPU and produces cleaner stems.
- **soundfile over torchaudio**: torchaudio >=2.x tries to load `torchcodec` DLLs at import time which fails on Windows without a "full-shared" ffmpeg build. soundfile just works.
- **pyin over Basic Pitch**: Basic Pitch requires TensorFlow <2.15, which conflicts with Python 3.12. pyin is slower but dependency-free and accurate enough for monophonic stems.
- **In-memory job store**: No Redis needed for a single-instance demo. The job dict is fine for a portfolio project.
- **Progress via sync callbacks**: FastAPI background tasks run in a thread pool. Simple float writes to a shared dict are thread-safe under CPython's GIL, so no locks needed for progress updates.

---

*Built with React, FastAPI, and a lot of patience for audio library dependency conflicts.*

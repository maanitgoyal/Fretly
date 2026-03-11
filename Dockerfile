# Hugging Face Spaces requires Docker spaces to expose port 7860
FROM python:3.12-slim

WORKDIR /app

# System deps: ffmpeg for audio, libsndfile for soundfile
RUN apt-get update && apt-get install -y \
    ffmpeg \
    libsndfile1 \
    libsndfile1-dev \
    && rm -rf /var/lib/apt/lists/*

# Install Python deps first (layer cache)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Temp dirs for audio processing
RUN mkdir -p /tmp/fretly/uploads /tmp/fretly/stems /tmp/fretly/midi /tmp/fretly/exports

# HF Spaces expects port 7860
EXPOSE 7860

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "7860"]

# syntax=docker/dockerfile:1

FROM python:3.11.12-slim-bookworm AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# System build dependencies for Python packages
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    gcc \
    g++ \
    libffi-dev \
    libssl-dev \
    portaudio19-dev \
    libasound2-dev \
    ffmpeg \
    flac \
    espeak-ng \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./

# Remove torch-related pins; torch is installed at runtime based on GPU detection.
RUN grep -v -E '^(torch|torchvision|triton-rocm)=' requirements.txt > requirements.docker.txt

RUN python -m pip install --upgrade pip && \
    python -m pip wheel --wheel-dir /wheels -r requirements.docker.txt && \
    python -m pip wheel --wheel-dir /wheels gunicorn==21.2.0


FROM python:3.11.12-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Runtime dependencies for audio + TTS
RUN apt-get update && apt-get install -y --no-install-recommends \
    libasound2 \
    libportaudio2 \
    ffmpeg \
    flac \
    espeak-ng \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /wheels /wheels
COPY requirements.txt ./

RUN grep -v -E '^(torch|torchvision|triton-rocm)=' requirements.txt > requirements.docker.txt && \
    python -m pip install --no-cache-dir --no-index --find-links=/wheels -r requirements.docker.txt && \
    python -m pip install --no-cache-dir --no-index --find-links=/wheels gunicorn==21.2.0

COPY . .

COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

EXPOSE 5000

ENTRYPOINT ["/entrypoint.sh"]
CMD ["gunicorn", "-b", "0.0.0.0:5000", "app:app"]

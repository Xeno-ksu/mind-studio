FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MINDCUT_CONTAINER=1 \
    MINDCUT_DATA_DIR=/data \
    HF_HOME=/cache/huggingface

# FFmpeg includes libass and H.264 support in Debian; captions need installed fonts.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates ffmpeg fonts-dejavu-core libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 mindcut \
    && useradd --uid 10001 --gid mindcut --create-home --shell /usr/sbin/nologin mindcut \
    && mkdir -p /app /data /cache/huggingface \
    && chown -R mindcut:mindcut /app /data /cache

WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt

# Use an explicit source allowlist. Local projects and credentials never enter the image.
COPY --chown=mindcut:mindcut *.py ./
COPY --chown=mindcut:mindcut static/ ./static/

USER 10001:10001
EXPOSE 8000
STOPSIGNAL SIGTERM

# One process owns the local work queues; do not scale this service or add workers.
CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]

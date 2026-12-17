FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FACE_ARCFACE_MODEL=w600k_r50.onnx \
    PORT=7860

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    libglib2.0-0 \
    libgl1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies first for better Docker layer caching
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

# Pre-download YuNet + 2d106det + ArcFace w600k_r50 ONNX models into the image
COPY scripts ./scripts
RUN python scripts/download_models.py

# Copy backend application source
COPY backend ./backend

# Run as non-root UID 1000 as expected by Hugging Face Spaces
RUN useradd -m -u 1000 user \
    && mkdir -p /app/backend/storage/biometrics \
    && chown -R 1000:1000 /app

USER 1000

EXPOSE 7860

CMD ["sh", "-c", "cd /app/backend && alembic upgrade head && python ../scripts/bootstrap_admin.py && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860} --workers 1"]

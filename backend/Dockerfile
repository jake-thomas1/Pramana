# Pramana backend. Build from the repository root:
#
#   docker build -f backend/Dockerfile --target backend -t pramana-backend .
#   docker build -f backend/Dockerfile -t pramana-demo .        # public demo
#
# See docs/deploy_demo.md. API keys are given when the container starts, never here.

FROM python:3.12-slim AS backend

RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.lock /tmp/requirements.lock
RUN pip install --no-cache-dir -r /tmp/requirements.lock

# Include the search model, so the container starts without downloading it
ENV FASTEMBED_CACHE_PATH=/opt/models
RUN python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-base-en-v1.5')" \
    && chmod -R a+rX /opt/models

WORKDIR /app/backend
COPY service/src/powermind_rag /app/service/src/powermind_rag
COPY backend/app /app/backend/app

ENV PYTHONPATH=/app/service/src \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    POWERMIND_STORAGE_DIR=/app/service/storage \
    POWERMIND_DEVICE=api \
    HF_HUB_OFFLINE=1 \
    PORT=8080

EXPOSE 8080
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]


# The demo adds only the three public reports, named one by one, so an uploaded
# document can never end up in the image.
FROM backend AS demo

COPY service/evals /app/service/evals
COPY service/storage/AEL_Earnings_Presentation_Q2-FY26_copy /app/service/storage/AEL_Earnings_Presentation_Q2-FY26_copy
COPY service/storage/AEL_Press_Release_Q2_FY26_copy /app/service/storage/AEL_Press_Release_Q2_FY26_copy
COPY service/storage/AELBoardoutcome041120251_copy /app/service/storage/AELBoardoutcome041120251_copy

RUN useradd --create-home pramana
USER pramana
# Gemini steps in when NVIDIA's free service stalls, so visitors are not left waiting
ENV DEMO_MODE=1 \
    POWERMIND_GENERATION_PROVIDER=nvidia_gemini \
    POWERMIND_IMAGE_PROVIDER=gemini_nvidia

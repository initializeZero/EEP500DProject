# CoursePilot: Streamlit app for Azure Container Apps (or any container host).
#   docker build -t coursepilot .
#   docker run --rm -p 8501:8501 --env-file .env coursepilot
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/opt/hf \
    HF_HUB_DISABLE_TELEMETRY=1

WORKDIR /app

# CPU-only PyTorch first (a few hundred MB instead of several GB of CUDA libraries).
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch==2.14.1

COPY requirements-deploy.txt .
RUN pip install -r requirements-deploy.txt

# Bake the embedding model into the image so a cold start never downloads it.
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')" \
    && chmod -R a+rX /opt/hf
ENV HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 \
    COURSEPILOT_SESSION_ARCHIVE=0

COPY .streamlit ./.streamlit
COPY coursepilot ./coursepilot
COPY ui ./ui
COPY app.py .
# From eval/ only what the app reads at runtime: the sample course and the benchmark summary (Agent Lab).
COPY eval/fixtures/fixture_course.json ./eval/fixtures/fixture_course.json
COPY eval/reports/cost_summary.json ./eval/reports/cost_summary.json

# Run as an unprivileged user; data/ is the only place the app writes (Agent Lab session CSVs).
RUN useradd --create-home --uid 1000 app && mkdir -p /app/data && chown -R app:app /app/data
USER app

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=4)"

CMD ["streamlit", "run", "app.py", \
     "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true", \
     "--browser.gatherUsageStats=false", "--server.maxUploadSize=50"]

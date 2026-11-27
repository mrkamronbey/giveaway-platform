# Python image shared by: api, bot, worker, scheduler, migrate (and tests)
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    TZ=UTC
WORKDIR /app
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt
COPY backend/ /app/
COPY bot/ /app/bot/
RUN useradd --uid 1000 --create-home app \
    && mkdir -p /app/media \
    && chown -R app:app /app/media
USER app

# ---- test image: docker compose --profile test run --rm tests
FROM base AS test
USER root
COPY backend/requirements-dev.txt /tmp/requirements-dev.txt
RUN pip install -r /tmp/requirements-dev.txt
COPY tests/ /app/tests/
COPY pytest.ini /app/pytest.ini
RUN chown -R app:app /app/tests
USER app
# no cache: /app is not writable for the app user
CMD ["pytest", "-q", "-p", "no:cacheprovider"]

# ---- production image (default target)
FROM base AS runtime
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*", "--workers", "2"]

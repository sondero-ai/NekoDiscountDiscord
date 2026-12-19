# syntax=docker/dockerfile:1
# Production image for the NekoDiscount bot.
# The recommended deployment is systemd (see docs/DEPLOYMENT.md); this image is for
# hosts without it.
FROM python:3.12-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Asia/Jakarta

WORKDIR /app

# Dependencies first for better layer caching.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py ./
COPY src ./src
COPY config.example.json ./

RUN useradd --create-home --uid 10001 bot \
    && mkdir -p logs data \
    && chown -R bot:bot /app
USER bot

# .env is injected at run time (docker run --env-file .env ...); never baked in.
# Mount a volume on /app/data so config, cache and price history survive a restart.
CMD ["python", "main.py"]

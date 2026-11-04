# syntax=docker/dockerfile:1
# Production image for the NekoDiscount bot.
# The VPS runs it under systemd; this image is for portability (CI, other hosts).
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
COPY config.example.json global_settings.json user_settings.json wishlists.json ./

RUN useradd --create-home --uid 10001 bot \
    && mkdir -p logs \
    && chown -R bot:bot /app
USER bot

# .env is injected at run time (docker run --env-file .env ...); never baked in.
CMD ["python", "main.py"]

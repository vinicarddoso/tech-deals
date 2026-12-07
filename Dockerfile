FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATABASE_PATH=/app/data/techdeals.db

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir . \
    && useradd --create-home --uid 1000 bot \
    && mkdir -p /app/data && chown bot:bot /app/data

USER bot
VOLUME /app/data
CMD ["python", "-m", "techdeals"]

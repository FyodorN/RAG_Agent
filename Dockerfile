# syntax=docker/dockerfile:1.7

########################################
# Stage 1: builder -- установка зависимостей
########################################
FROM python:3.12-slim-bookworm AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --upgrade pip

# Копируем только манифест зависимостей (layer caching):
# перестраивается только при изменении pyproject.toml
COPY pyproject.toml README.md ./

# Создаём заглушку app/ чтобы hatchling смог разрешить зависимости проекта
# без реального исходного кода (он будет скопирован в runtime stage)
RUN mkdir -p app && touch app/__init__.py

# Устанавливаем production-зависимости в системный Python
RUN pip install . --no-cache-dir

########################################
# Stage 2: runtime -- минимальный образ
########################################
FROM python:3.12-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONFAULTHANDLER=1

# Создаём non-root пользователя (security best practice)
RUN groupadd --gid 10001 appgroup && \
    useradd --uid 10001 --gid appgroup --create-home --shell /usr/sbin/nologin appuser

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Копируем установленные пакеты из builder stage
COPY --from=builder /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Копируем исходный код (отдельный COPY для лучшего кэширования слоёв)
COPY app/ ./app/
COPY knowledge_base/ ./knowledge_base/
COPY pyproject.toml README.md ./

RUN chown -R appuser:appgroup /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD curl -fsS http://127.0.0.1:8000/health || exit 1

# ВАЖНО: --workers 1
# InMemoryMemoryStore хранит сессии в RAM одного процесса.
# При --workers > 1 каждый worker имеет отдельный store --> сессии не разделяются.
# Для production масштабирования: перейти на RedisMemoryStore и увеличить workers.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
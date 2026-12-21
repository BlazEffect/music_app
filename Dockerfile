FROM ghcr.io/astral-sh/uv:0.12.10 AS uv

FROM python:3.13-slim-bookworm AS dependencies
WORKDIR /app
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy

RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc libc6-dev libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY --from=uv /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --group deploy --no-install-project

FROM python:3.13-slim-bookworm AS app
WORKDIR /app
ENV PATH="/app/.venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends libpq5 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 django \
    && useradd --uid 10001 --gid django --no-create-home --no-log-init --shell /usr/sbin/nologin django \
    && install -d -o django -g django /app/staticfiles

COPY --from=dependencies /app/.venv /app/.venv
COPY --chmod=u=rwX,go=rX manage.py ./
COPY --chmod=u=rwX,go=rX apps/ ./apps/
COPY --chmod=u=rwX,go=rX config/ ./config/
COPY --chmod=u=rwX,go=rX static/ ./static/
COPY --chmod=u=rwX,go=rX templates/ ./templates/

USER django
CMD ["gunicorn", "config.wsgi:application", "--bind=0.0.0.0:8000", "--workers=2", "--access-logfile=-", "--no-control-socket"]

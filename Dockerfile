# The Janus server with the web app, the in-app docs and every server extra in one image.
# Guide: docs/docs/docker.md. Checked by scripts/docker_smoke.sh (CI job `docker-smoke`).

FROM node:22.22.2-slim AS frontend
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS backend
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/opt/janus
WORKDIR /build
# The locked dependencies first, so a code change does not reinstall them.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --extra whatsapp --extra documents --extra postgres
# hatch_build.py copies the migrations, the web app and the docs into the installed package.
COPY . .
COPY --from=frontend /build/frontend/dist ./frontend/dist
RUN uv sync --frozen --no-dev --no-editable --extra whatsapp --extra documents --extra postgres

FROM python:3.12-slim
# Neonize (WhatsApp) recognizes media types with libmagic.
RUN apt-get update && apt-get install -y --no-install-recommends libmagic1 && rm -rf /var/lib/apt/lists/*
RUN useradd --uid 1000 --create-home janus && install -d -o janus -g janus -m 700 /data
COPY --from=backend /opt/janus /opt/janus
COPY docker/entrypoint.sh docker/healthcheck.py /opt/docker/
# Everything Janus keeps is below /data: settings, database, encryption key, WhatsApp sessions,
# images, log and the single-instance lock. A new image replaces the code, so no self-update.
ENV PATH=/opt/janus/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    XDG_CONFIG_HOME=/data/config \
    XDG_DATA_HOME=/data/share \
    XDG_STATE_HOME=/data/state \
    HOST=0.0.0.0 \
    JANUS_SERVER_MODE=true \
    JANUS_AUTO_UPDATE_ENABLED=false
USER janus
WORKDIR /data
VOLUME /data
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=10s --start-period=90s --start-interval=2s CMD ["python", "/opt/docker/healthcheck.py"]
ENTRYPOINT ["sh", "/opt/docker/entrypoint.sh"]
CMD ["janus", "start"]

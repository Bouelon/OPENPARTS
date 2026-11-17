# syntax=docker/dockerfile:1
# Images Python d'OpenParts. Cibles : « api » et « worker ».
# Contexte de build : la racine du dépôt.

ARG PYTHON_VERSION=3.13

# ---------------------------------------------------------------- dépendances
FROM python:${PYTHON_VERSION}-slim AS build
ARG UV_VERSION=0.13.9
ARG PACKAGE
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
# Certificat d'autorité supplémentaire, facultatif (proxy TLS d'entreprise) :
# secret de build « extra_ca », voir docs/architecture.md.
RUN --mount=type=secret,id=extra_ca,required=false \
    if [ -s /run/secrets/extra_ca ]; then export PIP_CERT=/run/secrets/extra_ca; fi; \
    pip install --no-cache-dir "uv==${UV_VERSION}"
WORKDIR /src

# Dépendances d'abord (couche mise en cache tant que uv.lock ne change pas).
COPY pyproject.toml uv.lock ./
COPY api/pyproject.toml api/pyproject.toml
COPY worker/pyproject.toml worker/pyproject.toml
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=secret,id=extra_ca,required=false \
    if [ -s /run/secrets/extra_ca ]; then export SSL_CERT_FILE=/run/secrets/extra_ca; fi; \
    uv sync --frozen --no-dev --no-install-workspace --package "${PACKAGE}"

# Puis le code de l'espace de travail, installé de façon non éditable.
COPY api api
COPY worker worker
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=secret,id=extra_ca,required=false \
    if [ -s /run/secrets/extra_ca ]; then export SSL_CERT_FILE=/run/secrets/extra_ca; fi; \
    uv sync --frozen --no-dev --no-editable --package "${PACKAGE}"

# ---------------------------------------------------------------- base d'exécution
FROM python:${PYTHON_VERSION}-slim AS runtime
RUN useradd --system --uid 10001 --user-group --no-create-home --shell /usr/sbin/nologin openparts \
    && install -d -o 10001 -g 10001 -m 0750 /builds
COPY --from=build /opt/venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
USER openparts:openparts

# ---------------------------------------------------------------- api
FROM runtime AS api
COPY --chown=root:root api/alembic.ini /app/alembic.ini
COPY --chown=root:root api/migrations /app/migrations
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request,sys; sys.exit(urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=2).status != 200)"]
CMD ["uvicorn", "openparts.api.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--no-server-header"]

# ---------------------------------------------------------------- worker
FROM runtime AS worker
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-m", "openparts_worker.healthcheck"]
CMD ["dramatiq", "openparts_worker.main", "--processes", "2", "--threads", "4"]

"""API HTTP du runner : ``POST /v1/runs`` exécute une tâche de build et attend sa fin.

Lancement : ``uvicorn openparts_worker.runner.app:create_app --factory``.
Toutes les requêtes (sauf ``/health``) exigent le jeton partagé
``OPENPARTS_RUNNER_TOKEN`` (en-tête ``Authorization: Bearer …``).
"""

from __future__ import annotations

import asyncio
import hmac
import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any, Literal

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field

from openparts_worker.runner.docker_api import DockerClient, DockerError
from openparts_worker.runner.settings import RunnerSettings, get_runner_settings
from openparts_worker.runner.specs import (
    SANDBOX_LABEL,
    SpecError,
    Supports,
    Task,
    container_spec,
    embed_command,
    openscad_command,
    slice_command,
)

logger = logging.getLogger(__name__)


class RunRequest(BaseModel):
    """Tâche à exécuter pour un job."""

    model_config = ConfigDict(extra="forbid")

    job_id: uuid.UUID
    task: Task
    entrypoint: str | None = Field(default=None, max_length=255)
    parameters: dict[str, Any] = Field(default_factory=dict)
    metadata: dict[str, str] = Field(default_factory=dict, max_length=10)
    """Titre, auteurs, licence… inscrits dans le 3MF (build OpenSCAD seulement)."""
    layer_height_mm: float = 0.2
    infill_percent: int = 20
    supports: Supports = Supports.NONE


class RunResponse(BaseModel):
    """Résultat d'exécution."""

    exit_code: int | None
    timed_out: bool
    oom_killed: bool
    duration_s: float
    timeout_s: int
    logs: str


class Health(BaseModel):
    """État du runner."""

    status: Literal["ok", "error"]


def build_command(request: RunRequest) -> list[str]:
    """Commande du conteneur pour la requête (lève SpecError si invalide)."""
    if request.task is Task.OPENSCAD:
        if request.entrypoint is None:
            raise SpecError("point d'entrée manquant")
        return openscad_command(request.entrypoint, request.parameters, request.metadata)
    if request.task is Task.EMBED:
        return embed_command()
    return slice_command(request.layer_height_mm, request.infill_percent, request.supports)


def create_app(
    settings: RunnerSettings | None = None, *, docker: DockerClient | None = None
) -> FastAPI:
    """Application du runner. ``docker`` remplace le client réel (tests)."""
    config = settings or get_runner_settings()
    semaphore = asyncio.Semaphore(config.max_concurrent_runs)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if docker is not None:
            app.state.docker = docker
            yield
            return
        async with httpx.AsyncClient(
            base_url=str(config.docker_url), timeout=httpx.Timeout(30, connect=5)
        ) as client:
            app.state.docker = DockerClient(client, config.docker_api_version)
            await _remove_leftovers(app.state.docker)
            yield

    def require_token(authorization: Annotated[str | None, Header()] = None) -> None:
        expected = f"Bearer {config.runner_token.get_secret_value()}"
        if authorization is None or not hmac.compare_digest(authorization, expected):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "jeton invalide")

    app = FastAPI(title="OpenParts runner", lifespan=lifespan, docs_url=None, redoc_url=None)

    @app.get("/health", response_model=Health)
    async def health(request: Request) -> Health:
        try:
            await request.app.state.docker.ping()
        except (DockerError, httpx.HTTPError):
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Docker injoignable") from None
        return Health(status="ok")

    @app.post("/v1/runs", response_model=RunResponse, dependencies=[Depends(require_token)])
    async def run(body: RunRequest, request: Request) -> RunResponse:
        try:
            command = build_command(body)
        except SpecError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        spec = container_spec(config, body.job_id, body.task, command)
        name = f"openparts-{body.task.value}-{body.job_id}-{uuid.uuid4().hex[:8]}"
        client: DockerClient = request.app.state.docker
        async with semaphore:
            logger.info("lancement %s pour le job %s", body.task.value, body.job_id)
            try:
                outcome = await client.run(
                    spec, name, config.build_timeout_s, config.log_tail_lines
                )
            except DockerError as exc:
                logger.exception("échec Docker pour le job %s", body.job_id)
                raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc
        return RunResponse(
            exit_code=outcome.exit_code,
            timed_out=outcome.timed_out,
            oom_killed=outcome.oom_killed,
            duration_s=outcome.duration_s,
            timeout_s=config.build_timeout_s,
            logs=outcome.logs,
        )

    return app


async def _remove_leftovers(client: DockerClient) -> None:
    """Supprime les conteneurs de build orphelins (runner redémarré en cours de build)."""
    try:
        for container_id in await client.list_by_label(SANDBOX_LABEL):
            await client.remove(container_id)
    except (DockerError, httpx.HTTPError):
        logger.warning("nettoyage des conteneurs orphelins impossible")

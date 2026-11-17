"""Routes de santé : ``/health`` (dépendances) et ``/health/live`` (processus)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel, Field

from openparts import __version__
from openparts.api.deps import get_resources
from openparts.health import run_checks

router = APIRouter(tags=["santé"])


class CheckReport(BaseModel):
    """État d'une dépendance."""

    status: Literal["ok", "error"]
    latency_ms: float = Field(description="Durée de la vérification, en millisecondes.")
    error: str | None = Field(default=None, description="Type d'erreur, si la vérification échoue.")


class HealthReport(BaseModel):
    """État global de l'API et de ses dépendances."""

    status: Literal["ok", "error"]
    version: str
    checks: dict[str, CheckReport]


class LiveReport(BaseModel):
    """Le processus répond."""

    status: Literal["ok"] = "ok"


@router.get(
    "/health",
    name="get_health",
    summary="État de l'API et de ses dépendances",
    response_model=HealthReport,
    responses={
        503: {"model": HealthReport, "description": "Au moins une dépendance est en panne."}
    },
)
async def health(request: Request, response: Response) -> HealthReport:
    """Vérifie PostgreSQL, Valkey, Meilisearch et le stockage objet.

    Renvoie 200 si tout répond, 503 sinon.
    """
    resources = get_resources(request)
    results = await run_checks(resources.health_checks, resources.settings.health_timeout_s)
    healthy = all(r.status == "ok" for r in results.values())
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthReport(
        status="ok" if healthy else "error",
        version=__version__,
        checks={
            name: CheckReport(status=r.status, latency_ms=r.latency_ms, error=r.error)
            for name, r in results.items()
        },
    )


@router.get(
    "/health/live", name="get_liveness", summary="Le processus répond", response_model=LiveReport
)
async def live() -> LiveReport:
    """Ne vérifie aucune dépendance : sert de sonde de vivacité."""
    return LiveReport()

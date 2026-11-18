"""Webhooks des forges : un nouveau tag est indexé sans attendre la vérification périodique.

Un seul point d'entrée pour toutes les forges (GitHub, GitLab, Forgejo, Gitea…) :
le webhook n'est qu'un signal « relis le dépôt ». Son contenu n'est pas lu et
n'a pas besoin d'être signé : la plateforme relit elle-même les tags dans le
dépôt, qui reste la seule source de vérité. Un appel forgé ne peut donc rien
publier ; il ne fait que déclencher une lecture, et les lectures ne s'empilent
pas (une seule indexation en attente par pièce, et un délai minimal entre deux).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Response, status

from openparts.api.catalog_schemas import HookOut
from openparts.api.deps import ResourcesDep, SessionDep
from openparts.api.routes.catalog import NOT_FOUND, piece_by_slug, visible
from openparts.services.pieces import request_check

router = APIRouter(prefix="/hooks", tags=["webhooks"])


@router.post(
    "/{host}/{owner}/{repo}",
    summary="Webhook d'une forge",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=HookOut,
    responses={200: {"model": HookOut, "description": "Test de la forge (ping)."}, **NOT_FOUND},
)
async def piece_hook(
    host: str,
    owner: str,
    repo: str,
    *,
    session: SessionDep,
    resources: ResourcesDep,
    response: Response,
    x_github_event: Annotated[str | None, Header(include_in_schema=False)] = None,
) -> HookOut:
    """Relit les tags du dépôt `hôte/propriétaire/dépôt` et indexe les nouvelles versions.

    À déclarer dans les réglages du dépôt sur la forge, pour les événements
    « push » ou « tag » (type de contenu indifférent, secret inutile). La pièce
    doit déjà être enregistrée (`POST /pieces`).
    """
    piece = visible(await piece_by_slug(session, host, owner, repo))
    if x_github_event == "ping":
        response.status_code = status.HTTP_200_OK
        return HookOut(status="pong")
    if resources.broker is None:  # pragma: no cover - erreur de configuration
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "file de tâches indisponible")
    outcome = await request_check(session, resources.broker, resources.settings, piece)
    return HookOut(status=outcome.status, job_id=outcome.job.id)

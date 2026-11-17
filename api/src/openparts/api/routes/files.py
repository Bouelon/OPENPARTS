"""Téléchargement des fichiers produits."""

from __future__ import annotations

import asyncio
import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import RedirectResponse

from openparts.api.deps import ResourcesDep, SessionDep
from openparts.api.schemas import ErrorOut
from openparts.db.models import Artifact, Piece, Version
from openparts.services.artifacts import download_filename

router = APIRouter(prefix="/files", tags=["fichiers"])


@router.get(
    "/{artifact_id}",
    summary="Télécharger un fichier",
    status_code=status.HTTP_307_TEMPORARY_REDIRECT,
    response_class=RedirectResponse,
    responses={
        307: {
            "description": "Redirection vers une URL signée du stockage, valable quelques minutes."
        },
        404: {"model": ErrorOut, "description": "Fichier introuvable."},
    },
)
async def download_file(
    artifact_id: uuid.UUID,
    session: SessionDep,
    resources: ResourcesDep,
    inline: Annotated[
        bool, Query(description="Afficher dans le navigateur (vignettes) au lieu de télécharger.")
    ] = False,
) -> RedirectResponse:
    """Redirige vers une URL signée. Le lien `/files/{id}` est stable et peut être
    partagé ; l'URL signée, elle, expire (`OPENPARTS_DOWNLOAD_URL_TTL_S`)."""
    artifact = await session.get(Artifact, artifact_id)
    if artifact is None or resources.storage is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "fichier introuvable")
    version = await session.get_one(Version, artifact.version_id)
    piece = await session.get_one(Piece, version.piece_id)
    ttl = resources.settings.download_url_ttl_s
    url = await asyncio.to_thread(
        resources.storage.presigned_url,
        artifact.storage_key,
        download_filename(piece.repo, version.tag, artifact.kind),
        ttl,
        inline=inline,
    )
    # L'URL signée expire : la redirection ne doit pas être gardée longtemps en cache.
    headers = {"Cache-Control": f"private, max-age={min(ttl // 2, 300)}"}
    return RedirectResponse(url, status_code=status.HTTP_307_TEMPORARY_REDIRECT, headers=headers)

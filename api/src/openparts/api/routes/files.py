"""Téléchargement des fichiers produits."""

from __future__ import annotations

import asyncio
import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status
from fastapi.responses import RedirectResponse

from openparts.api.deps import ResourcesDep, SessionDep
from openparts.api.schemas import ErrorOut
from openparts.db.models import Artifact, ArtifactKind, ClickAction, Piece, Version
from openparts.manifest import Manifest
from openparts.services.artifacts import download_filename, parameters_hash
from openparts.services.clicks import record_click

router = APIRouter(prefix="/files", tags=["fichiers"])


@router.get(
    "/{artifact_id}/{filename}",
    include_in_schema=False,
    status_code=status.HTTP_307_TEMPORARY_REDIRECT,
    response_class=RedirectResponse,
)
async def download_named_file(
    artifact_id: uuid.UUID,
    filename: str,
    session: SessionDep,
    resources: ResourcesDep,
    inline: bool = False,
) -> RedirectResponse:
    """Même fichier que `/files/{id}`, avec son nom à la fin du chemin."""
    del filename  # purement indicatif
    return await download_file(artifact_id, session, resources, inline)


@router.post(
    "/{artifact_id}/clicks",
    summary="Compter un clic sur un fichier",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses={404: {"model": ErrorOut, "description": "Fichier introuvable."}},
)
async def count_click(
    artifact_id: uuid.UUID,
    session: SessionDep,
    action: Annotated[
        ClickAction,
        Query(description="« download » : lien de téléchargement ; « slicer » : trancheur."),
    ],
) -> Response:
    """Le site signale un clic sur « Télécharger » ou « Ouvrir dans le trancheur ».

    Seul un total par fichier, par jour et par geste est gardé : ni adresse, ni
    cookie, ni identifiant du visiteur."""
    if not await record_click(session, artifact_id, action):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "fichier introuvable")
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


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
        410: {"model": ErrorOut, "description": "Pièce retirée du catalogue."},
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
    partagé ; l'URL signée, elle, expire (`OPENPARTS_DOWNLOAD_URL_TTL_S`).

    Le nom du fichier peut être ajouté au chemin (`/files/{id}/cale-v1.0.0.3mf`) :
    il est ignoré par l'API, mais permet aux trancheurs de reconnaître le format."""
    artifact = await session.get(Artifact, artifact_id)
    if artifact is None or resources.storage is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "fichier introuvable")
    version = await session.get_one(Version, artifact.version_id)
    piece = await session.get_one(Piece, version.piece_id)
    if piece.hidden_at is not None:
        raise HTTPException(status.HTTP_410_GONE, "pièce retirée du catalogue")
    ttl = resources.settings.download_url_ttl_s
    reference = parameters_hash(Manifest.model_validate(version.manifest).default_parameters())
    variant = None
    if artifact.kind is not ArtifactKind.SOURCE and artifact.parameters_hash != reference:
        variant = artifact.parameters_hash
    url = await asyncio.to_thread(
        resources.storage.presigned_url,
        artifact.storage_key,
        download_filename(
            piece.repo,
            version.tag,
            artifact.kind,
            variant=variant,
            content_type=artifact.content_type,
        ),
        ttl,
        inline=inline,
    )
    # L'URL signée expire : la redirection ne doit pas être gardée longtemps en cache.
    headers = {"Cache-Control": f"private, max-age={min(ttl // 2, 300)}"}
    return RedirectResponse(url, status_code=status.HTTP_307_TEMPORARY_REDIRECT, headers=headers)

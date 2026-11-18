"""Variantes d'une version : le personnalisateur du site.

``POST`` demande une variante (valeurs de paramètres) : elle est servie si elle
existe déjà, sinon construite dans le bac à sable puis validée. ``GET`` suit
son état par son empreinte, jusqu'à ce que les fichiers soient prêts.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response, status

from openparts.api.catalog_schemas import VariantIn, VariantOut
from openparts.api.deps import ResourcesDep, SessionDep
from openparts.api.routes.catalog import (
    NOT_FOUND,
    build_out,
    files_out,
    validation_out,
    visible,
)
from openparts.api.schemas import ErrorOut
from openparts.db.models import Piece, Version
from openparts.services.catalog import versions_of
from openparts.services.variants import (
    VariantBusyError,
    VariantError,
    VariantState,
    find_variant,
    request_variant,
)

router = APIRouter(prefix="/pieces/{piece_id}/versions/{tag}/variants", tags=["variantes"])

RESPONSES: dict[int | str, dict[str, Any]] = {
    **NOT_FOUND,
    422: {"model": ErrorOut, "description": "Valeurs refusées."},
    503: {"model": ErrorOut, "description": "Trop de variantes en construction."},
}


async def target(session: SessionDep, piece_id: uuid.UUID, tag: str) -> tuple[Piece, Version]:
    """Pièce publiée et version désignée."""
    piece = visible(await session.get(Piece, piece_id))
    versions = (await versions_of(session, [piece.id]))[piece.id]
    version = next((v for v in versions if v.tag == tag), None)
    if version is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "version introuvable")
    return piece, version


def variant_out(
    request: Request, piece: Piece, version: Version, state: VariantState
) -> VariantOut:
    """Variante, telle que le site l'affiche."""
    return VariantOut(
        parameters_hash=state.parameters_hash,
        parameters=state.parameters,
        reference=state.reference,
        status=state.status,
        error=state.error,
        build=build_out(state.build),
        validation=validation_out(state.validation),
        files=files_out(
            request,
            piece.repo,
            version.tag,
            state.files,
            variant=None if state.reference else state.parameters_hash,
        ),
    )


@router.post(
    "",
    summary="Demander une variante",
    response_model=VariantOut,
    status_code=status.HTTP_202_ACCEPTED,
    responses={200: {"model": VariantOut, "description": "Variante déjà prête."}, **RESPONSES},
)
async def create_variant(
    piece_id: uuid.UUID,
    tag: str,
    body: VariantIn,
    *,
    request: Request,
    session: SessionDep,
    resources: ResourcesDep,
    response: Response,
) -> VariantOut:
    """Construit la version avec ces valeurs (dans les limites du manifeste).

    Réponse 200 si la variante est déjà prête, 202 sinon : suivez-la avec
    `GET …/variants/{parameters_hash}`. Les valeurs absentes gardent leur
    valeur par défaut ; les valeurs par défaut désignent la version elle-même.
    """
    if resources.broker is None:  # pragma: no cover - erreur de configuration
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "file de tâches indisponible")
    piece, version = await target(session, piece_id, tag)
    try:
        state = await request_variant(
            session,
            resources.broker,
            resources.settings,
            piece=piece,
            version=version,
            values=body.parameters,
        )
    except VariantError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except VariantBusyError as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "beaucoup de variantes sont en construction : réessayez dans une minute",
            headers={"Retry-After": "60"},
        ) from exc
    if state.status != "building":
        response.status_code = status.HTTP_200_OK
    return variant_out(request, piece, version, state)


@router.get(
    "/{parameters_hash}",
    summary="État d'une variante",
    response_model=VariantOut,
    responses=NOT_FOUND,
)
async def get_variant(
    piece_id: uuid.UUID,
    tag: str,
    parameters_hash: str,
    *,
    request: Request,
    session: SessionDep,
    response: Response,
) -> VariantOut:
    """Valeurs, construction, validation et fichiers d'une variante déjà demandée."""
    piece, version = await target(session, piece_id, tag)
    state = await find_variant(session, version, parameters_hash.lower()[:64])
    if state is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "variante introuvable")
    if state.status == "building" or state.validation is None or not state.validation.finished_at:
        response.headers["Cache-Control"] = "no-store"
    return variant_out(request, piece, version, state)

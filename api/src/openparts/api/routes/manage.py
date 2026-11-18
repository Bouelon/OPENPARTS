"""Gestion d'une pièce par les comptes qui administrent son dépôt.

Toutes les routes exigent une session ; celles qui modifient exigent aussi le
jeton anti-CSRF. Elles restent accessibles pour une pièce retirée, pour que
le compte qui l'a retirée puisse la republier.
"""

from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, HTTPException, Response, status

from openparts.api.account_schemas import CheckOut, ClaimOut, HideIn, ManageOut
from openparts.api.auth_deps import AccountDep, CsrfDep
from openparts.api.deps import ResourcesDep, SessionDep
from openparts.api.routes.auth import provider_out
from openparts.api.routes.catalog import piece_by_slug
from openparts.api.schemas import ErrorOut
from openparts.db.models import Piece, PieceClaim
from openparts.services.accounts import (
    NotManagerError,
    OwnershipError,
    claim_of,
    hide_by_manager,
    show_by_manager,
    start_tag_claim,
    verify_tag,
)
from openparts.services.catalog import sync_search
from openparts.services.pieces import request_check

router = APIRouter(prefix="/pieces/by-slug/{host}/{owner}/{repo}/gestion", tags=["comptes"])

ERRORS: dict[int | str, dict[str, object]] = {
    401: {"model": ErrorOut, "description": "Connexion nécessaire."},
    403: {"model": ErrorOut, "description": "Action réservée aux comptes qui gèrent la pièce."},
    404: {"model": ErrorOut, "description": "Pièce introuvable."},
}


async def find(session: SessionDep, host: str, owner: str, repo: str) -> Piece:
    """Pièce désignée (retirée ou non), 404 sinon."""
    piece = await piece_by_slug(session, host, owner, repo)
    if piece is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "pièce introuvable")
    return piece


def claim_out(claim: PieceClaim | None) -> ClaimOut | None:
    """Revendication, telle que le site l'affiche."""
    if claim is None:
        return None
    pending_tag = claim.verified_at is None and claim.code is not None
    return ClaimOut(
        method=claim.method,
        verified=claim.verified_at is not None,
        tag=verify_tag(claim.code) if pending_tag and claim.code else None,
        expires_at=claim.expires_at if claim.verified_at is None else None,
    )


@router.get("", summary="Ce que je peux faire sur cette pièce", responses=ERRORS)
async def manage_state(
    host: str,
    owner: str,
    repo: str,
    *,
    session: SessionDep,
    resources: ResourcesDep,
    account: AccountDep,
    response: Response,
) -> ManageOut:
    """Gestion de la pièce par le compte connecté, et moyens de la prouver."""
    response.headers["Cache-Control"] = "private, no-store"
    piece = await find(session, host, owner, repo)
    claim = await claim_of(session, piece, account)
    settings = resources.settings
    return ManageOut(
        piece_id=piece.id,
        manages=claim is not None and claim.verified_at is not None,
        claim=claim_out(claim),
        providers=[provider_out(p) for p in settings.oauth_providers if p.host == piece.host],
        hidden=piece.hidden_at is not None,
        hidden_by_manager=piece.hidden_at is not None and piece.hidden_by_id is not None,
    )


@router.post("/tag", summary="Prouver la gestion par un tag", responses=ERRORS)
async def start_tag(
    host: str,
    owner: str,
    repo: str,
    *,
    session: SessionDep,
    resources: ResourcesDep,
    account: AccountDep,
    _csrf: CsrfDep,
) -> ClaimOut:
    """Donne le tag à pousser dans le dépôt (le même tant qu'il est valable).

    Une fois le tag poussé, demandez une relecture (`POST …/gestion/relecture`) :
    la gestion est confirmée dès que le tag est vu. Le tag peut ensuite être supprimé.
    """
    piece = await find(session, host, owner, repo)
    claim = await start_tag_claim(
        session, piece, account, ttl_h=resources.settings.claim_ttl_h, now=dt.datetime.now(dt.UTC)
    )
    await session.commit()
    result = claim_out(claim)
    assert result is not None  # noqa: S101
    return result


@router.post("/relecture", summary="Relire le dépôt maintenant", responses=ERRORS)
async def recheck(
    host: str,
    owner: str,
    repo: str,
    *,
    session: SessionDep,
    resources: ResourcesDep,
    account: AccountDep,
    _csrf: CsrfDep,
) -> CheckOut:
    """Relit les tags du dépôt : nouvelles versions, et tag de vérification éventuel.

    Réservé aux comptes qui gèrent la pièce ou attendent la vérification d'un tag.
    """
    piece = await find(session, host, owner, repo)
    claim = await claim_of(session, piece, account)
    if claim is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "aucune gestion ni vérification en cours")
    if piece.hidden_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "pièce retirée du catalogue")
    if resources.broker is None:  # pragma: no cover - erreur de configuration
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "file de tâches indisponible")
    outcome = await request_check(session, resources.broker, resources.settings, piece)
    return CheckOut(status=outcome.status, job_id=outcome.job.id)


@router.post(
    "/retrait",
    summary="Retirer la pièce du catalogue",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses=ERRORS,
)
async def hide(
    host: str,
    owner: str,
    repo: str,
    body: HideIn,
    *,
    session: SessionDep,
    resources: ResourcesDep,
    account: AccountDep,
    _csrf: CsrfDep,
) -> Response:
    """Retire la pièce (liste, recherche, fiche et fichiers). Annulable par le même moyen."""
    piece = await find(session, host, owner, repo)
    try:
        await hide_by_manager(session, piece, account, body.reason, dt.datetime.now(dt.UTC))
    except OwnershipError as exc:
        raise HTTPException(_status(exc), str(exc)) from exc
    if resources.search is not None:
        await sync_search(session, resources.search, [piece.id])
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/republication",
    summary="Republier la pièce",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses=ERRORS,
)
async def show(
    host: str,
    owner: str,
    repo: str,
    *,
    session: SessionDep,
    resources: ResourcesDep,
    account: AccountDep,
    _csrf: CsrfDep,
) -> Response:
    """Republie une pièce retirée par un compte qui la gère."""
    piece = await find(session, host, owner, repo)
    try:
        await show_by_manager(session, piece, account)
    except OwnershipError as exc:
        raise HTTPException(_status(exc), str(exc)) from exc
    if resources.search is not None:
        await sync_search(session, resources.search, [piece.id])
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _status(exc: OwnershipError) -> int:
    """403 si le compte ne gère pas la pièce, 409 sinon (état incompatible)."""
    if isinstance(exc, NotManagerError):
        return status.HTTP_403_FORBIDDEN
    return status.HTTP_409_CONFLICT

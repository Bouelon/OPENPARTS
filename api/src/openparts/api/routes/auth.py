"""Connexion par une forge (OAuth2 avec PKCE), déconnexion, compte connecté.

Déroulé :

1. ``GET /auth/login/{forge}?next=/p/…`` : l'état (``state``), le vérificateur
   PKCE et la page de retour sont signés dans un cookie de courte durée, puis
   le navigateur part vers la forge ;
2. ``GET /auth/callback/{forge}`` : l'état est vérifié, le code échangé contre
   un jeton, le profil lu, le compte créé ou mis à jour, la session ouverte ;
   avec ``claim``, la forge confirme aussi les droits sur le dépôt de la pièce.
   Le jeton de la forge est ensuite oublié.

Seules les pages du site sont acceptées comme destination de retour (chemin
commençant par « / ») : pas de redirection ouverte vers un autre site.
"""

from __future__ import annotations

import datetime as dt
import logging
import secrets
from typing import Annotated
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, HTTPException, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from openparts.api.account_schemas import AuthConfigOut, MeOut, ProviderOut, account_out
from openparts.api.auth_deps import (
    OAUTH_COOKIE,
    SESSION_COOKIE,
    CsrfDep,
    CurrentAccountDep,
    clear_session_cookies,
    secure_cookies,
    set_session_cookies,
)
from openparts.api.deps import ResourcesDep, SessionDep
from openparts.api.routes.catalog import api_url
from openparts.auth.forges import ForgeError, authorize_url, exchange_code, fetch_identity
from openparts.auth.forges import manages_repo as forge_manages_repo
from openparts.auth.tokens import new_token, pkce_challenge, sign, unsign
from openparts.config import OAuthProvider, Settings
from openparts.db.models import Account, Piece
from openparts.services.accounts import (
    close_session,
    confirm_by_forge,
    open_session,
    upsert_account,
)

router = APIRouter(prefix="/auth", tags=["comptes"])
logger = logging.getLogger(__name__)

#: Durée de l'aller-retour vers la forge.
OAUTH_TTL_S = 600
MAX_NEXT_LENGTH = 300


def safe_next(value: str | None) -> str:
    """Page de retour : un chemin du site uniquement, « / » sinon."""
    if (
        not value
        or len(value) > MAX_NEXT_LENGTH
        or not value.startswith("/")
        or value.startswith("//")
        or "\\" in value
        or any(ord(c) < 32 for c in value)
    ):
        return "/"
    return value


def with_flag(path: str, flag: str, value: str) -> str:
    """Ajoute un paramètre d'état à la page de retour (message affiché par le site)."""
    separator = "&" if "?" in path else "?"
    return f"{path}{separator}{urlencode({flag: value})}"


def provider_out(provider: OAuthProvider) -> ProviderOut:
    """Forge, telle qu'elle est présentée au site."""
    return ProviderOut(id=provider.id, name=provider.label, host=provider.host)


def enabled_provider(settings: Settings, provider_id: str) -> OAuthProvider:
    """Fournisseur configuré, si la connexion est activée (404 sinon)."""
    provider = settings.provider(provider_id) if settings.auth_enabled else None
    if provider is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "forge de connexion inconnue")
    return provider


def callback_url(request: Request, provider: OAuthProvider) -> str:
    """Adresse de retour déclarée dans l'application OAuth de la forge."""
    return api_url(request, f"/auth/callback/{provider.id}")


@router.get("/providers", summary="Forges de connexion", response_model=AuthConfigOut)
async def providers(resources: ResourcesDep) -> AuthConfigOut:
    """Forges où l'on peut se connecter (vide si la connexion n'est pas configurée)."""
    settings = resources.settings
    enabled = settings.auth_enabled
    return AuthConfigOut(
        enabled=enabled,
        providers=[provider_out(p) for p in settings.oauth_providers] if enabled else [],
    )


@router.get("/me", summary="Compte connecté", response_model=MeOut)
async def me(account: CurrentAccountDep, resources: ResourcesDep, response: Response) -> MeOut:
    """Compte de la session en cours, ou `null`."""
    response.headers["Cache-Control"] = "private, no-store"
    return MeOut(account=account_out(account, resources.settings) if account else None)


@router.get(
    "/login/{provider_id}",
    summary="Se connecter avec une forge",
    status_code=status.HTTP_307_TEMPORARY_REDIRECT,
    response_class=RedirectResponse,
    responses={404: {"description": "Forge de connexion inconnue."}},
)
async def login(
    provider_id: str,
    request: Request,
    resources: ResourcesDep,
    next_path: Annotated[str | None, Query(alias="next", description="Page de retour.")] = None,
    claim: Annotated[
        str | None,
        Query(description="Pièce (hôte/propriétaire/dépôt) dont prouver la gestion."),
    ] = None,
) -> RedirectResponse:
    """Redirige vers la page d'autorisation de la forge."""
    settings = resources.settings
    provider = enabled_provider(settings, provider_id)
    assert settings.secret_key is not None  # garanti par auth_enabled  # noqa: S101
    state = secrets.token_urlsafe(24)
    verifier = new_token()
    data = {
        "state": state,
        "verifier": verifier,
        "provider": provider.id,
        "next": safe_next(next_path),
        "claim": claim[:400] if claim else None,
    }
    target = authorize_url(
        provider,
        state=state,
        challenge=pkce_challenge(verifier),
        redirect_uri=callback_url(request, provider),
    )
    response = RedirectResponse(target, status_code=status.HTTP_307_TEMPORARY_REDIRECT)
    response.set_cookie(
        OAUTH_COOKIE,
        sign(data, settings.secret_key.get_secret_value(), ttl_s=OAUTH_TTL_S),
        max_age=OAUTH_TTL_S,
        httponly=True,
        secure=secure_cookies(request),
        samesite="lax",
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@router.get(
    "/callback/{provider_id}",
    summary="Retour de la forge",
    status_code=status.HTTP_307_TEMPORARY_REDIRECT,
    response_class=RedirectResponse,
    include_in_schema=False,
)
async def oauth_callback(
    provider_id: str,
    *,
    request: Request,
    session: SessionDep,
    resources: ResourcesDep,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    """Termine la connexion, puis renvoie vers la page d'origine du site."""
    settings = resources.settings
    provider = enabled_provider(settings, provider_id)
    assert settings.secret_key is not None  # noqa: S101
    raw = request.cookies.get(OAUTH_COOKIE)
    data = unsign(raw, settings.secret_key.get_secret_value()) if raw else None
    if data is None or data.get("provider") != provider.id:
        return _back(request, "/", "connexion", "expiree")
    next_path = safe_next(data.get("next"))
    if error or not code or not state or not secrets.compare_digest(state, data["state"]):
        return _back(request, next_path, "connexion", "annulee" if error else "refusee")

    http = resources.forge_http
    if http is None:  # pragma: no cover - erreur de configuration
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "client HTTP indisponible")
    now = dt.datetime.now(dt.UTC)
    try:
        token = await exchange_code(
            http,
            provider,
            code=code,
            verifier=data["verifier"],
            redirect_uri=callback_url(request, provider),
        )
        identity = await fetch_identity(http, provider, token)
        account = await upsert_account(session, provider.id, identity, now)
        outcome = None
        if data.get("claim"):
            outcome = await _claim(
                session,
                http,
                provider=provider,
                token=token,
                account=account,
                slug=data["claim"],
                now=now,
            )
    except ForgeError as exc:
        logger.warning("connexion %s impossible : %s", provider.id, exc)
        return _back(request, next_path, "connexion", "erreur")

    session_token = await open_session(
        session, account, ttl_days=settings.session_ttl_days, now=now
    )
    await session.commit()
    flag = ("gestion", outcome) if outcome else ("connexion", "ok")
    response = _back(request, next_path, *flag)
    set_session_cookies(request, response, session_token, settings.session_ttl_days * 86_400)
    return response


@router.post(
    "/logout",
    summary="Se déconnecter",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
async def logout(request: Request, session: SessionDep, _csrf: CsrfDep) -> Response:
    """Ferme la session en cours."""
    await close_session(session, request.cookies.get(SESSION_COOKIE))
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    clear_session_cookies(request, response)
    return response


async def _claim(
    session: SessionDep,
    http: httpx.AsyncClient,
    *,
    provider: OAuthProvider,
    token: str,
    account: Account,
    slug: str,
    now: dt.datetime,
) -> str:
    """Preuve de gestion par la forge ; renvoie « ok », « refus » ou « autre-forge »."""
    parts = slug.lower().split("/")
    if len(parts) != 3:
        return "refus"
    host, owner, repo = parts
    piece = await session.scalar(
        select(Piece).where(Piece.host == host, Piece.owner == owner, Piece.repo == repo)
    )
    if piece is None:
        return "refus"
    if piece.host != provider.host:
        return "autre-forge"
    if not await forge_manages_repo(http, provider, token, piece.owner, piece.repo):
        return "refus"
    await confirm_by_forge(session, piece, account, now)
    return "ok"


def _back(request: Request, path: str, flag: str, value: str) -> RedirectResponse:
    """Retour vers le site ; le cookie d'échange OAuth est effacé."""
    response = RedirectResponse(with_flag(path, flag, value), status_code=status.HTTP_303_SEE_OTHER)
    response.delete_cookie(OAUTH_COOKIE, secure=secure_cookies(request), samesite="lax")
    response.headers["Cache-Control"] = "no-store"
    return response

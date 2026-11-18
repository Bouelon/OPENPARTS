"""Échanges OAuth2 et API des forges : GitHub, GitLab, Forgejo (et Gitea, même API).

Trois opérations, les mêmes pour toutes les forges :

- :func:`authorize_url` : adresse où envoyer l'utilisateur (code d'autorisation,
  avec ``state`` et PKCE S256) ;
- :func:`exchange_code` : échange du code contre un jeton d'accès ;
- :func:`fetch_identity` et :func:`manages_repo` : identité de l'utilisateur, et
  droits d'administration sur un dépôt.

Le jeton d'accès n'est jamais stocké : il sert le temps du retour de la forge,
puis il est oublié. C'est important pour Forgejo et Gitea, dont les jetons OAuth
n'ont pas de portée limitée. Les forges contactées sont celles que
l'administrateur a configurées (``OPENPARTS_OAUTH_PROVIDERS``), jamais une
adresse fournie par l'utilisateur.

Documentation : GitHub « Authorizing OAuth apps » et « Get a repository »
(``permissions``) ; GitLab « OAuth 2.0 identity provider API » et « Projects
API » (``permissions.project_access`` et ``group_access``) ; Forgejo
« OAuth2 provider » et API ``/api/v1/repos/{owner}/{repo}`` (``permissions``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from urllib.parse import quote, urlencode

import httpx

if TYPE_CHECKING:
    from openparts.config import OAuthProvider

#: Rôle GitLab « Maintainer » : peut gérer le projet.
GITLAB_MAINTAINER = 40
#: Portées demandées : identité, et lecture des projets pour connaître son rôle.
GITLAB_SCOPES = "read_user read_api"


class ForgeError(Exception):
    """Échec d'un échange avec la forge. Le message, en français, est destiné à l'utilisateur."""


@dataclass(frozen=True, slots=True)
class Identity:
    """Utilisateur connecté, tel que la forge le décrit."""

    user_id: str
    login: str
    name: str | None
    avatar_url: str | None
    profile_url: str | None


def authorize_url(provider: OAuthProvider, *, state: str, challenge: str, redirect_uri: str) -> str:
    """Adresse de la page d'autorisation de la forge."""
    params = {
        "client_id": provider.client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    if provider.kind == "github":
        path = "/login/oauth/authorize"
        params["allow_signup"] = "true"
    elif provider.kind == "gitlab":
        path = "/oauth/authorize"
        params["scope"] = GITLAB_SCOPES
    else:
        path = "/login/oauth/authorize"
    return f"{provider.web_url}{path}?{urlencode(params)}"


async def exchange_code(
    http: httpx.AsyncClient,
    provider: OAuthProvider,
    *,
    code: str,
    verifier: str,
    redirect_uri: str,
) -> str:
    """Jeton d'accès obtenu contre le code d'autorisation."""
    path = "/oauth/token" if provider.kind == "gitlab" else "/login/oauth/access_token"
    data = {
        "client_id": provider.client_id,
        "client_secret": provider.client_secret.get_secret_value(),
        "code": code,
        "code_verifier": verifier,
        "grant_type": "authorization_code",
        "redirect_uri": redirect_uri,
    }
    body = await _json(
        http, "POST", f"{provider.web_url}{path}", data=data, what="l'échange du code"
    )
    token = body.get("access_token") if isinstance(body, dict) else None
    if not isinstance(token, str) or not token:
        raise ForgeError(f"{provider.label} a refusé la connexion")
    return token


async def fetch_identity(http: httpx.AsyncClient, provider: OAuthProvider, token: str) -> Identity:
    """Identité de l'utilisateur connecté."""
    body = await _json(
        http, "GET", f"{provider.api_base}/user", token=token, what="la lecture du profil"
    )
    if not isinstance(body, dict) or "id" not in body:
        raise ForgeError(f"profil illisible sur {provider.label}")
    login = str(body.get("login") or body.get("username") or "")
    if not login:
        raise ForgeError(f"profil illisible sur {provider.label}")
    name = body.get("name") or body.get("full_name") or None
    profile = body.get("html_url") or body.get("web_url") or f"{provider.web_url}/{login}"
    avatar = body.get("avatar_url") or None
    return Identity(
        user_id=str(body["id"]),
        login=login[:100],
        name=str(name)[:200] if name else None,
        avatar_url=_https(avatar),
        profile_url=_https(profile),
    )


async def manages_repo(
    http: httpx.AsyncClient, provider: OAuthProvider, token: str, owner: str, repo: str
) -> bool:
    """Vrai si l'utilisateur administre le dépôt (GitLab : rôle « Maintainer » ou plus)."""
    if provider.kind == "gitlab":
        url = f"{provider.api_base}/projects/{quote(f'{owner}/{repo}', safe='')}"
    else:
        url = f"{provider.api_base}/repos/{quote(owner, safe='')}/{quote(repo, safe='')}"
    body = await _json(http, "GET", url, token=token, what="la lecture du dépôt", missing_ok=True)
    if not isinstance(body, dict):
        return False
    permissions = body.get("permissions")
    if not isinstance(permissions, dict):
        return False
    if provider.kind == "gitlab":
        levels = [
            access.get("access_level", 0)
            for key in ("project_access", "group_access")
            if isinstance(access := permissions.get(key), dict)
        ]
        return max((lv for lv in levels if isinstance(lv, int)), default=0) >= GITLAB_MAINTAINER
    return bool(permissions.get("admin") or permissions.get("maintain"))


async def _json(
    http: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    what: str,
    token: str | None = None,
    data: dict[str, str] | None = None,
    missing_ok: bool = False,
) -> Any:
    headers = {"Accept": "application/json", "User-Agent": "OpenParts"}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    try:
        response = await http.request(method, url, headers=headers, data=data)
    except httpx.HTTPError as exc:
        raise ForgeError(f"forge injoignable pendant {what}") from exc
    if missing_ok and response.status_code in {403, 404}:
        return None
    if response.status_code >= 400:
        raise ForgeError(f"la forge a répondu {response.status_code} pendant {what}")
    try:
        return response.json()
    except ValueError as exc:
        raise ForgeError(f"réponse illisible de la forge pendant {what}") from exc


def _https(value: object) -> str | None:
    """Adresse https gardée telle quelle (affichée sur le site), sinon rien."""
    if isinstance(value, str) and value.startswith("https://") and len(value) <= 500:
        return value
    return None

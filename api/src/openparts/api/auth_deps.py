"""Session du visiteur (cookie) et protection contre les requêtes forgées (CSRF).

- ``op_session`` : jeton de session, ``HttpOnly``, ``SameSite=Lax``, ``Secure``
  dès que le site est servi en https ;
- ``XSRF-TOKEN`` : jeton lisible par le site, recopié par Angular dans l'en-tête
  ``X-XSRF-TOKEN`` de chaque requête qui modifie quelque chose ; l'API vérifie
  que les deux concordent (« double soumission »), en plus de ``SameSite``.
"""

from __future__ import annotations

import datetime as dt
import hmac
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, Response, status

from openparts.api.deps import SessionDep, get_resources
from openparts.auth.tokens import new_token
from openparts.db.models import Account
from openparts.services.accounts import account_for_token

SESSION_COOKIE = "op_session"
XSRF_COOKIE = "XSRF-TOKEN"
OAUTH_COOKIE = "op_oauth"


def secure_cookies(request: Request) -> bool:
    """Cookies ``Secure`` si le site public est en https."""
    public = get_resources(request).settings.public_api_url
    scheme = public.scheme if public is not None else request.url.scheme
    return scheme == "https"


def set_session_cookies(request: Request, response: Response, token: str, max_age: int) -> None:
    """Pose le cookie de session et un nouveau jeton anti-CSRF."""
    secure = secure_cookies(request)
    response.set_cookie(
        SESSION_COOKIE, token, max_age=max_age, httponly=True, secure=secure, samesite="lax"
    )
    response.set_cookie(
        XSRF_COOKIE, new_token(), max_age=max_age, httponly=False, secure=secure, samesite="lax"
    )


def clear_session_cookies(request: Request, response: Response) -> None:
    """Efface les cookies de session."""
    secure = secure_cookies(request)
    for name in (SESSION_COOKIE, XSRF_COOKIE):
        response.delete_cookie(name, secure=secure, samesite="lax")


async def current_account(request: Request, session: SessionDep) -> Account | None:
    """Compte connecté, ou None (toujours None si la connexion est désactivée)."""
    if not get_resources(request).settings.auth_enabled:
        return None
    token = request.cookies.get(SESSION_COOKIE)
    return await account_for_token(session, token, dt.datetime.now(dt.UTC))


CurrentAccountDep = Annotated[Account | None, Depends(current_account)]


async def require_account(account: CurrentAccountDep) -> Account:
    """Compte connecté obligatoire (401 sinon)."""
    if account is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "connexion nécessaire")
    return account


AccountDep = Annotated[Account, Depends(require_account)]


async def check_csrf(
    request: Request,
    x_xsrf_token: Annotated[str | None, Header(include_in_schema=False)] = None,
) -> None:
    """Le jeton de l'en-tête doit être celui du cookie (requêtes qui modifient)."""
    cookie = request.cookies.get(XSRF_COOKIE)
    if not cookie or not x_xsrf_token or not hmac.compare_digest(cookie, x_xsrf_token):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "jeton anti-falsification absent ou invalide"
        )


CsrfDep = Annotated[None, Depends(check_csrf)]

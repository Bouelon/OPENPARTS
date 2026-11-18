"""Échanges avec GitHub, GitLab et Forgejo, sur un serveur HTTP simulé."""

from __future__ import annotations

import json
from collections.abc import Callable
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from pydantic import SecretStr

from openparts.auth.forges import (
    ForgeError,
    authorize_url,
    exchange_code,
    fetch_identity,
    manages_repo,
)
from openparts.config import OAuthProvider

GITHUB = OAuthProvider(
    id="github",
    kind="github",
    host="github.com",
    client_id="gh-id",
    client_secret=SecretStr("gh-secret"),
)
GITLAB = OAuthProvider(
    id="gitlab",
    kind="gitlab",
    host="gitlab.com",
    client_id="gl-id",
    client_secret=SecretStr("gl-secret"),
)
CODEBERG = OAuthProvider(
    id="codeberg",
    kind="forgejo",
    host="codeberg.org",
    name="Codeberg",
    client_id="cb-id",
    client_secret=SecretStr("cb-secret"),
)

Handler = Callable[[httpx.Request], httpx.Response]


def client(handler: Handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def query(url: str) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}


def test_adresses_des_api() -> None:
    assert GITHUB.api_base == "https://api.github.com"
    assert GITLAB.api_base == "https://gitlab.com/api/v4"
    assert CODEBERG.api_base == "https://codeberg.org/api/v1"
    enterprise = GITHUB.model_copy(update={"host": "git.corp.fr"})
    assert enterprise.api_base == "https://git.corp.fr/api/v3"
    assert CODEBERG.label == "Codeberg"
    assert GITLAB.label == "gitlab.com"


@pytest.mark.parametrize(
    ("provider", "path", "scope"),
    [
        (GITHUB, "https://github.com/login/oauth/authorize", None),
        (GITLAB, "https://gitlab.com/oauth/authorize", "read_user read_api"),
        (CODEBERG, "https://codeberg.org/login/oauth/authorize", None),
    ],
)
def test_page_d_autorisation(provider: OAuthProvider, path: str, scope: str | None) -> None:
    url = authorize_url(provider, state="etat", challenge="defi", redirect_uri="https://o.fr/cb")
    assert url.split("?")[0] == path
    params = query(url)
    assert params["client_id"] == provider.client_id
    assert params["state"] == "etat"
    assert params["code_challenge"] == "defi"
    assert params["code_challenge_method"] == "S256"
    assert params["redirect_uri"] == "https://o.fr/cb"
    assert params["response_type"] == "code"
    assert params.get("scope") == scope
    assert provider.client_secret.get_secret_value() not in url


@pytest.mark.parametrize(
    ("provider", "token_url"),
    [
        (GITHUB, "https://github.com/login/oauth/access_token"),
        (GITLAB, "https://gitlab.com/oauth/token"),
        (CODEBERG, "https://codeberg.org/login/oauth/access_token"),
    ],
)
async def test_echange_du_code(provider: OAuthProvider, token_url: str) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"access_token": "jeton", "token_type": "bearer"})

    async with client(handler) as http:
        token = await exchange_code(
            http, provider, code="code", verifier="verif", redirect_uri="https://o.fr/cb"
        )
    assert token == "jeton"
    [request] = seen
    assert str(request.url) == token_url
    form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
    assert form["code"] == "code"
    assert form["code_verifier"] == "verif"
    assert form["client_secret"] == provider.client_secret.get_secret_value()
    assert form["grant_type"] == "authorization_code"
    assert request.headers["accept"] == "application/json"


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, json={"error": "bad_verification_code"}),
        httpx.Response(401, json={"error": "invalid_client"}),
        httpx.Response(200, text="pas du json"),
    ],
)
async def test_echange_refuse(response: httpx.Response) -> None:
    async with client(lambda request: response) as http:
        with pytest.raises(ForgeError):
            await exchange_code(http, GITHUB, code="c", verifier="v", redirect_uri="https://o/cb")


async def test_forge_injoignable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refusé")

    async with client(handler) as http:
        with pytest.raises(ForgeError, match="injoignable"):
            await fetch_identity(http, GITHUB, "jeton")


@pytest.mark.parametrize(
    ("provider", "body", "expected"),
    [
        (
            GITHUB,
            {
                "id": 42,
                "login": "camille",
                "name": "Camille M.",
                "avatar_url": "https://avatars.githubusercontent.com/u/42",
                "html_url": "https://github.com/camille",
            },
            ("42", "camille", "Camille M.", "https://github.com/camille"),
        ),
        (
            GITLAB,
            {
                "id": 7,
                "username": "dom",
                "name": "Dominique",
                "avatar_url": "https://gitlab.com/uploads/a.png",
                "web_url": "https://gitlab.com/dom",
            },
            ("7", "dom", "Dominique", "https://gitlab.com/dom"),
        ),
        (
            CODEBERG,
            {"id": 3, "login": "sam", "full_name": "", "avatar_url": "http://insecure/a.png"},
            ("3", "sam", None, "https://codeberg.org/sam"),
        ),
    ],
)
async def test_identite(
    provider: OAuthProvider, body: dict[str, object], expected: tuple[str, ...]
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == f"{provider.api_base}/user"
        assert request.headers["authorization"] == "Bearer jeton"
        return httpx.Response(200, json=body)

    async with client(handler) as http:
        identity = await fetch_identity(http, provider, "jeton")
    assert (identity.user_id, identity.login, identity.name, identity.profile_url) == expected
    if provider is CODEBERG:
        assert identity.avatar_url is None  # adresse non https ignorée


async def test_profil_illisible() -> None:
    async with client(lambda request: httpx.Response(200, json={"login": "x"})) as http:
        with pytest.raises(ForgeError, match="profil illisible"):
            await fetch_identity(http, GITHUB, "jeton")


@pytest.mark.parametrize(
    ("provider", "url", "body", "expected"),
    [
        (
            GITHUB,
            "https://api.github.com/repos/atelier/cale",
            {"permissions": {"admin": True, "push": True}},
            True,
        ),
        (
            GITHUB,
            "https://api.github.com/repos/atelier/cale",
            {"permissions": {"admin": False, "maintain": True}},
            True,
        ),
        (
            GITHUB,
            "https://api.github.com/repos/atelier/cale",
            {"permissions": {"admin": False, "push": True}},
            False,
        ),
        (GITHUB, "https://api.github.com/repos/atelier/cale", {"name": "cale"}, False),
        (
            GITLAB,
            "https://gitlab.com/api/v4/projects/atelier%2Fcale",
            {"permissions": {"project_access": {"access_level": 40}, "group_access": None}},
            True,
        ),
        (
            GITLAB,
            "https://gitlab.com/api/v4/projects/atelier%2Fcale",
            {"permissions": {"project_access": None, "group_access": {"access_level": 50}}},
            True,
        ),
        (
            GITLAB,
            "https://gitlab.com/api/v4/projects/atelier%2Fcale",
            {"permissions": {"project_access": {"access_level": 30}, "group_access": None}},
            False,
        ),
        (
            CODEBERG,
            "https://codeberg.org/api/v1/repos/atelier/cale",
            {"permissions": {"admin": True, "push": True, "pull": True}},
            True,
        ),
        (
            CODEBERG,
            "https://codeberg.org/api/v1/repos/atelier/cale",
            {"permissions": {"admin": False, "push": True, "pull": True}},
            False,
        ),
    ],
)
async def test_droits_sur_le_depot(
    provider: OAuthProvider, url: str, body: dict[str, object], expected: bool
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == url
        return httpx.Response(200, content=json.dumps(body))

    async with client(handler) as http:
        assert await manages_repo(http, provider, "jeton", "atelier", "cale") is expected


@pytest.mark.parametrize("code", [403, 404])
async def test_depot_invisible(code: int) -> None:
    async with client(lambda request: httpx.Response(code)) as http:
        assert await manages_repo(http, GITHUB, "jeton", "a", "b") is False

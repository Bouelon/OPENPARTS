"""Connexion OAuth (forge simulée), session, CSRF, gestion d'une pièce."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from dramatiq.brokers.stub import StubBroker
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession, async_sessionmaker

from openparts.api.app import create_app
from openparts.api.deps import Resources
from openparts.api.routes.auth import safe_next
from openparts.db.models import Account, ClaimMethod, Piece, PieceClaim
from openparts.queue import Queue
from tests.fakes import FakeStorage
from tests.helpers import make_settings

pytestmark = pytest.mark.db

PROVIDERS = (
    {
        "id": "github",
        "kind": "github",
        "host": "github.com",
        "name": "GitHub",
        "client_id": "gh-id",
        "client_secret": "gh-secret",
    },
    {
        "id": "codeberg",
        "kind": "forgejo",
        "host": "codeberg.org",
        "name": "Codeberg",
        "client_id": "cb-id",
        "client_secret": "cb-secret",
    },
)
PAGE = "/p/github.com/atelier/cale"
SLUG = "github.com/atelier/cale"
MANAGE = f"/pieces/by-slug/{SLUG}/gestion"


class FakeGitHub:
    """GitHub simulé : jeton, profil, droits sur les dépôts."""

    def __init__(self) -> None:
        self.admin = True
        self.user_id = 42
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if path == "/login/oauth/access_token":
            form = parse_qs(request.content.decode())
            if form.get("code") != ["bon-code"] or not form.get("code_verifier"):
                return httpx.Response(200, json={"error": "bad_verification_code"})
            return httpx.Response(200, json={"access_token": "jeton-forge"})
        assert request.headers["authorization"] == "Bearer jeton-forge"
        if path == "/user":
            return httpx.Response(
                200,
                json={
                    "id": self.user_id,
                    "login": "camille",
                    "name": "Camille",
                    "avatar_url": "https://avatars.example.org/42",
                    "html_url": "https://github.com/camille",
                },
            )
        if path == "/repos/atelier/cale":
            return httpx.Response(
                200, content=json.dumps({"permissions": {"admin": self.admin, "push": True}})
            )
        return httpx.Response(404)


@pytest.fixture
def forge() -> FakeGitHub:
    return FakeGitHub()


@pytest.fixture
def broker() -> StubBroker:
    stub = StubBroker()
    for queue in Queue:
        stub.declare_queue(queue.value)
    return stub


def resources(
    connection: AsyncConnection, broker: StubBroker, forge: FakeGitHub, **overrides: object
) -> Resources:
    settings: dict[str, object] = {
        "secret_key": "s" * 40,
        "oauth_providers": PROVIDERS,
        **overrides,
    }
    return Resources(
        settings=make_settings(**settings),
        sessionmaker=async_sessionmaker(
            bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        ),
        broker=broker,
        storage=FakeStorage(),
        forge_http=httpx.AsyncClient(transport=httpx.MockTransport(forge)),
    )


@pytest.fixture
async def client(
    connection: AsyncConnection, broker: StubBroker, forge: FakeGitHub
) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(resources=resources(connection, broker, forge))
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://api.test") as http:
            yield http


async def add_piece(session: AsyncSession, host: str = "github.com") -> Piece:
    piece = Piece(
        repo_url=f"https://{host}/atelier/cale",
        host=host,
        owner="atelier",
        repo="cale",
        name="Cale",
    )
    session.add(piece)
    await session.commit()
    return piece


async def login(
    client: httpx.AsyncClient, *, claim: str | None = SLUG, code: str = "bon-code"
) -> httpx.Response:
    """Parcours complet : départ vers la forge, puis retour."""
    params = {"next": PAGE, **({"claim": claim} if claim else {})}
    start = await client.get("/auth/login/github", params=params)
    assert start.status_code == 307
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    return await client.get("/auth/callback/github", params={"code": code, "state": state})


def xsrf(client: httpx.AsyncClient) -> dict[str, str]:
    return {"X-XSRF-TOKEN": client.cookies.get("XSRF-TOKEN") or ""}


# --------------------------------------------------------------------------- connexion


async def test_forges_proposees(client: httpx.AsyncClient) -> None:
    body = (await client.get("/auth/providers")).json()
    assert body["enabled"] is True
    assert [(p["id"], p["name"], p["host"]) for p in body["providers"]] == [
        ("github", "GitHub", "github.com"),
        ("codeberg", "Codeberg", "codeberg.org"),
    ]
    assert "gh-secret" not in json.dumps(body)


async def test_depart_vers_la_forge(client: httpx.AsyncClient) -> None:
    response = await client.get("/auth/login/github", params={"next": PAGE})
    assert response.status_code == 307
    location = urlsplit(response.headers["location"])
    assert (location.scheme, location.netloc, location.path) == (
        "https",
        "github.com",
        "/login/oauth/authorize",
    )
    params = {k: v[0] for k, v in parse_qs(location.query).items()}
    assert params["redirect_uri"] == "http://api.test/auth/callback/github"
    assert params["code_challenge_method"] == "S256"
    cookie = response.headers["set-cookie"]
    assert cookie.startswith("op_oauth=")
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie
    assert params["state"] not in cookie  # l'état est signé, pas lisible tel quel


async def test_connexion_complete(
    client: httpx.AsyncClient, session: AsyncSession, forge: FakeGitHub
) -> None:
    assert (await client.get("/auth/me")).json() == {"account": None}
    response = await login(client, claim=None)
    assert response.status_code == 303
    assert response.headers["location"] == f"{PAGE}?connexion=ok"
    assert client.cookies.get("op_session")
    assert client.cookies.get("XSRF-TOKEN")
    # Le cookie d'échange OAuth est effacé, la session est HttpOnly.
    cookies = response.headers.get_list("set-cookie")
    assert any(c.startswith("op_session=") and "HttpOnly" in c for c in cookies)
    assert any(c.startswith('op_oauth=""') for c in cookies)

    me = (await client.get("/auth/me")).json()["account"]
    assert me == {
        "login": "camille",
        "name": "Camille",
        "avatar_url": "https://avatars.example.org/42",
        "profile_url": "https://github.com/camille",
        "provider": "GitHub",
    }
    account = await session.scalar(select(Account))
    assert account is not None
    assert (account.provider, account.provider_user_id) == ("github", "42")
    # Le jeton de la forge n'est conservé nulle part.
    assert "jeton-forge" not in json.dumps(me)

    # Déconnexion : jeton anti-CSRF obligatoire.
    assert (await client.post("/auth/logout")).status_code == 403
    assert (await client.post("/auth/logout", headers={"X-XSRF-TOKEN": "faux"})).status_code == 403
    assert (await client.post("/auth/logout", headers=xsrf(client))).status_code == 204
    assert (await client.get("/auth/me")).json() == {"account": None}


@pytest.mark.parametrize(
    ("params", "flag"),
    [
        ({"error": "access_denied"}, "connexion=annulee"),
        ({"code": "bon-code", "state": "autre-etat"}, "connexion=refusee"),
        ({"code": "mauvais-code"}, "connexion=erreur"),
    ],
)
async def test_retours_en_echec(
    client: httpx.AsyncClient, params: dict[str, str], flag: str
) -> None:
    start = await client.get("/auth/login/github", params={"next": PAGE})
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    response = await client.get("/auth/callback/github", params={"state": state, **params})
    assert response.status_code == 303
    assert response.headers["location"] == f"{PAGE}?{flag}"
    assert client.cookies.get("op_session") is None


async def test_retour_sans_echange_en_cours(client: httpx.AsyncClient) -> None:
    response = await client.get("/auth/callback/github", params={"code": "c", "state": "s"})
    assert response.headers["location"] == "/?connexion=expiree"


async def test_retour_sur_une_autre_forge(client: httpx.AsyncClient) -> None:
    start = await client.get("/auth/login/github", params={"next": PAGE})
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    response = await client.get("/auth/callback/codeberg", params={"code": "c", "state": state})
    assert response.headers["location"] == "/?connexion=expiree"


async def test_forge_inconnue(client: httpx.AsyncClient) -> None:
    assert (await client.get("/auth/login/bitbucket")).status_code == 404
    assert (await client.get("/auth/callback/bitbucket")).status_code == 404


async def test_connexion_non_configuree(
    connection: AsyncConnection, broker: StubBroker, forge: FakeGitHub
) -> None:
    app = create_app(resources=resources(connection, broker, forge, secret_key=None))
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://api.test") as http:
            assert (await http.get("/auth/providers")).json() == {
                "enabled": False,
                "providers": [],
            }
            assert (await http.get("/auth/login/github")).status_code == 404


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("/p/github.com/a/b?v=v1.0.0", "/p/github.com/a/b?v=v1.0.0"),
        (None, "/"),
        ("", "/"),
        ("https://evil.example", "/"),
        ("//evil.example/x", "/"),
        ("/\\evil.example", "/"),
        ("/a\nb", "/"),
        ("/" + "x" * 400, "/"),
    ],
)
def test_page_de_retour_du_site_uniquement(value: str | None, expected: str) -> None:
    assert safe_next(value) == expected


# --------------------------------------------------------------------------- gestion


async def test_gestion_prouvee_par_github(client: httpx.AsyncClient, session: AsyncSession) -> None:
    piece = await add_piece(session)
    response = await login(client)
    assert response.headers["location"] == f"{PAGE}?gestion=ok"
    state = (await client.get(MANAGE)).json()
    assert state["manages"] is True
    assert state["claim"] == {
        "method": "forge",
        "verified": True,
        "tag": None,
        "expires_at": None,
    }
    assert [p["id"] for p in state["providers"]] == ["github"]
    detail = (await client.get(f"/pieces/by-slug/{SLUG}")).json()
    assert [m["login"] for m in detail["managers"]] == ["camille"]
    assert detail["id"] == str(piece.id)


async def test_droits_insuffisants(
    client: httpx.AsyncClient, session: AsyncSession, forge: FakeGitHub
) -> None:
    await add_piece(session)
    forge.admin = False
    response = await login(client)
    assert response.headers["location"] == f"{PAGE}?gestion=refus"
    # Connecté quand même, mais sans gérer la pièce.
    assert (await client.get(MANAGE)).json()["manages"] is False


async def test_piece_d_une_autre_forge(client: httpx.AsyncClient, session: AsyncSession) -> None:
    await add_piece(session, host="codeberg.org")
    response = await login(client, claim="codeberg.org/atelier/cale")
    assert response.headers["location"] == f"{PAGE}?gestion=autre-forge"


async def test_gestion_reservee_aux_comptes_connectes(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    await add_piece(session)
    assert (await client.get(MANAGE)).status_code == 401
    assert (await client.post(f"{MANAGE}/tag")).status_code in {401, 403}
    await login(client, claim=None)
    assert (await client.get("/pieces/by-slug/github.com/x/y/gestion")).status_code == 404


async def test_preuve_par_tag(
    client: httpx.AsyncClient, session: AsyncSession, broker: StubBroker
) -> None:
    await add_piece(session)
    await login(client, claim=None)
    assert (await client.post(f"{MANAGE}/relecture", headers=xsrf(client))).status_code == 403
    assert (await client.post(f"{MANAGE}/tag")).status_code == 403  # sans jeton anti-CSRF

    claim = (await client.post(f"{MANAGE}/tag", headers=xsrf(client))).json()
    assert claim["method"] == "tag"
    assert claim["verified"] is False
    assert claim["tag"].startswith("openparts-verify-")
    assert claim["expires_at"] is not None
    again = (await client.post(f"{MANAGE}/tag", headers=xsrf(client))).json()
    assert again["tag"] == claim["tag"]

    check = await client.post(f"{MANAGE}/relecture", headers=xsrf(client))
    assert check.status_code == 200
    assert check.json()["status"] == "queued"
    assert len(broker.queues[Queue.INDEX.value].queue) == 1

    # Le worker voit le tag : la gestion est confirmée.
    record = await session.scalar(select(PieceClaim))
    assert record is not None
    assert record.method is ClaimMethod.TAG
    record.verified_at = record.created_at
    await session.commit()
    assert (await client.get(MANAGE)).json()["manages"] is True


async def test_retrait_puis_republication(client: httpx.AsyncClient, session: AsyncSession) -> None:
    await add_piece(session)
    await login(client)
    assert (
        await client.post(f"{MANAGE}/retrait", json={"reason": "plus maintenue"})
    ).status_code == 403  # sans jeton anti-CSRF
    response = await client.post(
        f"{MANAGE}/retrait", json={"reason": "plus maintenue"}, headers=xsrf(client)
    )
    assert response.status_code == 204
    assert (await client.get(f"/pieces/by-slug/{SLUG}")).status_code == 410
    state = (await client.get(MANAGE)).json()
    assert (state["hidden"], state["hidden_by_manager"]) == (True, True)
    assert (await client.post(f"{MANAGE}/relecture", headers=xsrf(client))).status_code == 409

    again = await client.post(f"{MANAGE}/retrait", json={"reason": "x"}, headers=xsrf(client))
    assert again.status_code == 409
    assert (await client.post(f"{MANAGE}/republication", headers=xsrf(client))).status_code == 204
    assert (await client.get(f"/pieces/by-slug/{SLUG}")).status_code == 200


async def test_retrait_reserve_aux_gestionnaires(
    client: httpx.AsyncClient, session: AsyncSession, forge: FakeGitHub
) -> None:
    await add_piece(session)
    forge.admin = False
    await login(client)
    response = await client.post(f"{MANAGE}/retrait", json={"reason": "x"}, headers=xsrf(client))
    assert response.status_code == 403
    assert "seuls les comptes" in response.json()["detail"]


async def test_cookies_securises_en_https(
    connection: AsyncConnection, broker: StubBroker, forge: FakeGitHub
) -> None:
    app = create_app(
        resources=resources(
            connection, broker, forge, public_api_url="https://openparts.example/api"
        )
    )
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="https://api.test") as http:
            start = await http.get("/auth/login/github", params={"next": PAGE})
            location = parse_qs(urlsplit(start.headers["location"]).query)
            assert location["redirect_uri"] == [
                "https://openparts.example/api/auth/callback/github"
            ]
            assert "Secure" in start.headers["set-cookie"]
            response = await http.get(
                "/auth/callback/github", params={"code": "bon-code", "state": location["state"][0]}
            )
            cookies = response.headers.get_list("set-cookie")
            assert all("Secure" in c for c in cookies)


async def test_sessions_ignorees_si_la_connexion_est_desactivee(
    connection: AsyncConnection, broker: StubBroker, forge: FakeGitHub, session: AsyncSession
) -> None:
    await add_piece(session)
    app = create_app(resources=resources(connection, broker, forge))
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://api.test") as http:
            await login(http, claim=None)
            cookies = dict(http.cookies)
    disabled = create_app(resources=resources(connection, broker, forge, oauth_providers=()))
    async with disabled.router.lifespan_context(disabled):
        transport = httpx.ASGITransport(app=disabled)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://api.test", cookies=cookies
        ) as http:
            assert (await http.get("/auth/me")).json() == {"account": None}
            assert (await http.get(MANAGE)).status_code == 401

"""Limite de débit : adresse du client, catégories, compteurs, réponse 429."""

from __future__ import annotations

from collections.abc import AsyncIterator

import fakeredis
import httpx
import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from openparts.api.app import create_app
from openparts.api.deps import Resources
from openparts.api.ratelimit import (
    RateLimiter,
    Rule,
    bucket_of,
    category_of,
    client_address,
    parse_networks,
)
from tests.helpers import make_settings

TRUSTED = parse_networks(["127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "::1/128", "fc00::/7"])
RULES = {
    "read": Rule(3, 60),
    "write": Rule(2, 3600),
    "auth": Rule(2, 60),
    "hook": Rule(5, 60),
    "variant": Rule(5, 3600),
}


@pytest.mark.parametrize(
    ("method", "path", "expected"),
    [
        ("GET", "/pieces", "read"),
        ("GET", "/files/1/cale.stl", "read"),
        ("HEAD", "/search", "read"),
        ("POST", "/pieces", "write"),
        ("POST", "/pieces/by-slug/a/b/c/gestion/retrait", "write"),
        ("POST", "/auth/logout", "write"),
        ("GET", "/auth/login/github", "auth"),
        ("GET", "/auth/callback/github", "auth"),
        ("GET", "/auth/me", "read"),
        ("POST", "/hooks/github.com/a/b", "hook"),
        ("POST", "/pieces/1/versions/v1.0.0/variants", "variant"),
        ("GET", "/pieces/1/versions/v1.0.0/variants/abc", "read"),
        ("GET", "/health", None),
        ("GET", "/health/live", None),
        ("GET", "/healthz", "read"),
    ],
)
def test_categories(method: str, path: str, expected: str | None) -> None:
    assert category_of(method, path) == expected


@pytest.mark.parametrize(
    ("peer", "forwarded", "expected"),
    [
        # Client direct : l'en-tête est ignoré (falsification impossible).
        ("203.0.113.7", None, "203.0.113.7"),
        ("203.0.113.7", "198.51.100.1", "203.0.113.7"),
        # Derrière Caddy (réseau interne) : l'adresse transmise.
        ("172.18.0.5", "203.0.113.7", "203.0.113.7"),
        # Rendu serveur derrière Caddy : une chaîne de proxys de confiance.
        ("172.18.0.6", "203.0.113.7, 172.18.0.5", "203.0.113.7"),
        # Valeur ajoutée par le client avant Caddy : on garde la plus à droite non fiable.
        ("172.18.0.5", "198.51.100.1, 203.0.113.7", "203.0.113.7"),
        # Toute la chaîne est interne : sondes, appels internes, développement.
        ("172.18.0.5", None, None),
        ("127.0.0.1", "10.1.2.3", None),
        (None, None, None),
        # Formats avec port, IPv6 entre crochets.
        ("172.18.0.5", "203.0.113.7:51234", "203.0.113.7"),
        ("172.18.0.5", "[2001:db8::1]:443", "2001:db8::1"),
        ("172.18.0.5", "pas-une-adresse", "pas-une-adresse"),
    ],
)
def test_adresse_du_client(peer: str | None, forwarded: str | None, expected: str | None) -> None:
    assert client_address(peer, forwarded, TRUSTED) == expected


def test_regroupement_ipv6_par_reseau() -> None:
    assert bucket_of("203.0.113.7") == "203.0.113.7"
    assert bucket_of("2001:db8:1:2:aaaa::1") == bucket_of("2001:db8:1:2:bbbb::9")
    assert bucket_of("2001:db8:1:2::1") == "2001:db8:1:2::/64"
    assert bucket_of("2001:db8:1:3::1") != bucket_of("2001:db8:1:2::1")
    assert bucket_of("::ffff:203.0.113.7") == "203.0.113.7"


async def test_compteurs_a_fenetre_fixe() -> None:
    limiter = RateLimiter(fakeredis.FakeAsyncRedis(), RULES)  # type: ignore[arg-type]
    for _ in range(3):
        assert (await limiter.hit("read", "203.0.113.7", now=120.0)).allowed
    refused = await limiter.hit("read", "203.0.113.7", now=150.5)
    assert not refused.allowed
    assert refused.retry_after_s == 30  # fin de la fenêtre [120, 180)
    # Autre adresse, autre catégorie : compteurs séparés.
    assert (await limiter.hit("read", "198.51.100.1", now=150.5)).allowed
    assert (await limiter.hit("hook", "203.0.113.7", now=150.5)).allowed
    # Fenêtre suivante : de nouveau permis.
    assert (await limiter.hit("read", "203.0.113.7", now=180.0)).allowed


async def test_les_compteurs_expirent() -> None:
    valkey = fakeredis.FakeAsyncRedis()
    limiter = RateLimiter(valkey, RULES)  # type: ignore[arg-type]
    await limiter.hit("write", "203.0.113.7", now=7200.0)
    [key] = await valkey.keys("openparts:rl:*")
    assert key == b"openparts:rl:write:203.0.113.7:2"
    assert 3600 < await valkey.ttl(key) <= 3605


# --------------------------------------------------------------------------- application


class BrokenValkey:
    async def incr(self, key: str) -> int:
        raise RedisConnectionError("Valkey arrêté")


def app_resources(valkey: object) -> Resources:
    return Resources(
        settings=make_settings(),
        rate_limiter=RateLimiter(valkey, RULES),  # type: ignore[arg-type]
        trusted_proxies=TRUSTED,
    )


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(resources=app_resources(fakeredis.FakeAsyncRedis()))
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app, client=("172.18.0.5", 40000))
        async with httpx.AsyncClient(transport=transport, base_url="http://api.test") as http:
            yield http


def visitor(address: str) -> dict[str, str]:
    return {"X-Forwarded-For": address}


async def test_lectures_au_dela_du_plafond(client: httpx.AsyncClient) -> None:
    for _ in range(3):
        assert (await client.get("/rien", headers=visitor("203.0.113.7"))).status_code == 404
    response = await client.get("/rien", headers=visitor("203.0.113.7"))
    assert response.status_code == 429
    assert 1 <= int(response.headers["retry-after"]) <= 60
    assert response.json()["detail"].startswith("trop de requêtes : réessayez dans ")
    assert response.headers["cache-control"] == "no-store"
    # Un autre visiteur n'est pas touché.
    assert (await client.get("/rien", headers=visitor("198.51.100.1"))).status_code == 404


async def test_refus_en_anglais(client: httpx.AsyncClient) -> None:
    headers = {**visitor("203.0.113.8"), "Accept-Language": "en-GB,en;q=0.9"}
    for _ in range(3):
        assert (await client.get("/rien", headers=headers)).status_code == 404
    response = await client.get("/rien", headers=headers)
    assert response.status_code == 429
    assert response.json()["detail"].startswith("too many requests: try again in ")
    assert response.headers["retry-after"]


async def test_ecritures_plafond_separe(client: httpx.AsyncClient) -> None:
    for _ in range(2):
        assert (await client.post("/rien", headers=visitor("203.0.113.9"))).status_code != 429
    assert (await client.post("/rien", headers=visitor("203.0.113.9"))).status_code == 429
    # Les lectures restent permises.
    assert (await client.get("/rien", headers=visitor("203.0.113.9"))).status_code == 404


async def test_sondes_et_appels_internes_non_limites(client: httpx.AsyncClient) -> None:
    for _ in range(10):
        assert (await client.get("/health/live")).status_code == 200
        assert (await client.get("/rien")).status_code == 404  # sans adresse : interne


async def test_valkey_indisponible_le_site_reste_ouvert(caplog: pytest.LogCaptureFixture) -> None:
    app = create_app(resources=app_resources(BrokenValkey()))
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app, client=("203.0.113.7", 40000))
        async with httpx.AsyncClient(transport=transport, base_url="http://api.test") as http:
            for _ in range(5):
                assert (await http.get("/rien")).status_code == 404
    assert "Valkey ne répond pas" in caplog.text


async def test_limite_desactivee() -> None:
    app = create_app(resources=Resources(settings=make_settings()))
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app, client=("203.0.113.7", 40000))
        async with httpx.AsyncClient(transport=transport, base_url="http://api.test") as http:
            for _ in range(10):
                assert (await http.get("/rien")).status_code == 404

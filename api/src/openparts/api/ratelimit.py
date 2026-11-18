"""Limite de débit par adresse IP, devant toutes les routes de l'API.

Compteurs à fenêtre fixe dans Valkey (partagés entre les instances de l'API).
Chaque requête compte dans une seule catégorie, avec son propre plafond :

- ``read`` : lectures (catalogue, recherche, fiches, téléchargements) ;
- ``write`` : ajout d'une pièce et actions qui modifient (plafond horaire) ;
- ``auth`` : départs et retours de connexion OAuth ;
- ``variant`` : demandes de variantes (personnalisateur, plafond horaire) ;
- ``hook`` : webhooks des forges (une forge comme GitHub envoie depuis peu
  d'adresses pour beaucoup de dépôts : plafond large, la protection fine est
  par pièce, voir :func:`openparts.services.pieces.request_check`).

**Adresse du client.** L'API est derrière Caddy (et le rendu serveur du site).
L'en-tête ``X-Forwarded-For`` n'est cru que s'il vient d'un proxy de confiance
(``OPENPARTS_TRUSTED_PROXIES``, réseaux privés par défaut) : l'adresse retenue
est la plus à droite qui ne soit pas un proxy de confiance. Un client ne peut
donc pas s'en inventer une : Caddy remplace l'en-tête qu'il reçoit par
l'adresse réelle. Une requête dont toute la chaîne est de confiance (sondes de
santé, appels internes, développement local) n'est pas limitée. Les adresses
IPv6 sont regroupées par /64, la taille d'un réseau attribué à un abonné.

Si Valkey ne répond pas, les requêtes passent (avec un avertissement dans le
journal) : mieux vaut un site ouvert qu'un site arrêté.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import math
import time
from collections.abc import Awaitable, Callable, MutableMapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

from redis.exceptions import RedisError

if TYPE_CHECKING:
    from redis.asyncio import Redis

    from openparts.config import Settings

logger = logging.getLogger(__name__)

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

Category = Literal["read", "write", "auth", "hook", "variant"]
KEY_PREFIX = "openparts:rl"
IPV6_PREFIX = 64

Network = ipaddress.IPv4Network | ipaddress.IPv6Network


@dataclass(frozen=True, slots=True)
class Rule:
    """Plafond d'une catégorie : ``limit`` requêtes par fenêtre de ``period_s`` secondes."""

    limit: int
    period_s: int


@dataclass(frozen=True, slots=True)
class Verdict:
    """Décision pour une requête."""

    allowed: bool
    retry_after_s: int = 0


def rules_from(settings: Settings) -> dict[Category, Rule]:
    """Plafonds configurés."""
    return {
        "read": Rule(settings.rate_limit_read_per_min, 60),
        "write": Rule(settings.rate_limit_write_per_hour, 3600),
        "auth": Rule(settings.rate_limit_auth_per_min, 60),
        "hook": Rule(settings.rate_limit_hook_per_min, 60),
        "variant": Rule(settings.rate_limit_variant_per_hour, 3600),
    }


def category_of(method: str, path: str) -> Category | None:
    """Catégorie d'une requête ; None pour les sondes de santé (jamais limitées)."""
    if path == "/health" or path.startswith("/health/"):
        return None
    if path.startswith("/hooks/"):
        return "hook"
    if path.startswith(("/auth/login/", "/auth/callback/")):
        return "auth"
    if method not in {"GET", "HEAD", "OPTIONS"}:
        return "variant" if path.endswith("/variants") else "write"
    return "read"


def parse_networks(values: Sequence[str]) -> tuple[Network, ...]:
    """Réseaux de confiance (adresses seules acceptées, comme /32 ou /128)."""
    return tuple(ipaddress.ip_network(v.strip(), strict=False) for v in values if v.strip())


def client_address(
    peer: str | None, forwarded_for: str | None, trusted: Sequence[Network]
) -> str | None:
    """Adresse du client, ou None si toute la chaîne est de confiance (requête interne).

    ``peer`` est l'adresse de la connexion ; ``forwarded_for`` l'en-tête
    ``X-Forwarded-For``, lu seulement si ``peer`` est un proxy de confiance.
    """
    chain: list[str] = []
    if forwarded_for:
        chain = [part.strip() for part in forwarded_for.split(",") if part.strip()]
    hops = [*chain, peer or ""]
    for raw in reversed(hops):
        ip = _ip(raw)
        if ip is None:
            # Valeur illisible : on s'arrête là, sur le dernier saut sûr.
            return raw[:64] or None
        if not any(ip in network for network in trusted):
            return str(ip)
    return None


def bucket_of(address: str) -> str:
    """Clé de regroupement : l'adresse IPv4, ou le /64 d'une adresse IPv6."""
    ip = _ip(address)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is None:
        return str(ipaddress.ip_network(f"{ip}/{IPV6_PREFIX}", strict=False))
    return str(ip.ipv4_mapped if isinstance(ip, ipaddress.IPv6Address) else ip or address)


class RateLimiter:
    """Compteurs à fenêtre fixe dans Valkey."""

    def __init__(self, valkey: Redis, rules: dict[Category, Rule]) -> None:
        self.valkey = valkey
        self.rules = rules

    async def hit(self, category: Category, bucket: str, now: float | None = None) -> Verdict:
        """Compte la requête ; refusée au-delà du plafond de la fenêtre en cours."""
        rule = self.rules[category]
        moment = time.time() if now is None else now
        window = int(moment // rule.period_s)
        key = f"{KEY_PREFIX}:{category}:{bucket}:{window}"
        count = int(await self.valkey.incr(key))
        if count == 1:
            await self.valkey.expire(key, rule.period_s + 5)
        if count <= rule.limit:
            return Verdict(allowed=True)
        retry = math.ceil((window + 1) * rule.period_s - moment)
        return Verdict(allowed=False, retry_after_s=max(retry, 1))


class RateLimitMiddleware:
    """Middleware ASGI : réponse 429 (avec ``Retry-After``) au-delà du plafond."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        resources = getattr(scope["app"].state, "resources", None)
        limiter: RateLimiter | None = getattr(resources, "rate_limiter", None)
        category = category_of(scope["method"], _route_path(scope))
        if resources is None or limiter is None or category is None:
            await self.app(scope, receive, send)
            return
        address = client_address(
            (scope.get("client") or (None,))[0],
            _header(scope, b"x-forwarded-for"),
            resources.trusted_proxies,
        )
        if address is None:
            await self.app(scope, receive, send)
            return
        try:
            verdict = await limiter.hit(category, bucket_of(address))
        except RedisError:
            logger.warning("limite de débit inactive : Valkey ne répond pas")
            await self.app(scope, receive, send)
            return
        if verdict.allowed:
            await self.app(scope, receive, send)
            return
        await _too_many(send, verdict.retry_after_s)


def _route_path(scope: Scope) -> str:
    """Chemin sans le préfixe de publication (``/api`` derrière Caddy)."""
    path: str = scope.get("path", "")
    root: str = scope.get("root_path", "")
    if root and path.startswith(root):
        return path[len(root) :] or "/"
    return path


def _header(scope: Scope, name: bytes) -> str | None:
    values = [value for key, value in scope.get("headers", []) if key.lower() == name]
    if not values:
        return None
    return b",".join(values).decode("latin-1")


async def _too_many(send: Send, retry_after_s: int) -> None:
    body = json.dumps(
        {"detail": f"trop de requêtes : réessayez dans {retry_after_s} s"}, ensure_ascii=False
    ).encode()
    await send(
        {
            "type": "http.response.start",
            "status": 429,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
                (b"retry-after", str(retry_after_s).encode()),
                (b"cache-control", b"no-store"),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


def _ip(value: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    text = value.strip()
    if text.startswith("[") and "]" in text:  # [2001:db8::1]:443
        text = text[1 : text.index("]")]
    elif text.count(":") == 1:  # 203.0.113.7:51234
        text = text.split(":", 1)[0]
    try:
        return ipaddress.ip_address(text.split("%", 1)[0])
    except ValueError:
        return None

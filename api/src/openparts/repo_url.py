"""Validation des URL de dépôts git (protection contre les requêtes vers le réseau interne).

Une URL de pièce est acceptée si :

- son schéma est ``https`` ;
- son hôte est un nom de domaine public (ni adresse IP, ni nom local comme
  ``localhost`` ou ``nas.lan``) ;
- son hôte est autorisé (``OPENPARTS_ALLOWED_GIT_HOSTS`` : une liste, ou « * »
  pour toute forge publique) et n'est pas bloqué (``OPENPARTS_BLOCKED_GIT_HOSTS``,
  sous-domaines compris) ;
- elle ne contient ni identifiants, ni port, ni paramètres, ni fragment ;
- son chemin est exactement ``/propriétaire/dépôt`` (``.git`` final toléré) ;
- toutes les adresses IP de l'hôte sont publiques (vérifié au moment du clonage,
  et l'adresse vérifiée est ensuite imposée au client git : pas de
  « DNS rebinding »).

Les hôtes de développement (``OPENPARTS_INSECURE_GIT_HOSTS``, interdits en
production) acceptent ``http``, un port explicite et les adresses privées : ils
servent aux dépôts d'exemple servis dans Docker Compose et aux tests.
"""

from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from openparts.config import Settings

MAX_URL_LENGTH = 500
_SEGMENT_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,99}$")
_HOST_RE = re.compile(r"^[a-z0-9.-]{1,253}$")
_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_TLD_RE = re.compile(r"^(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})$")
#: Valeur de ``allowed_hosts`` qui accepte toute forge publique.
ANY_HOST = "*"
#: Suffixes réservés aux réseaux privés ou aux tests (RFC 2606, 6761, 6762, 8375).
_LOCAL_SUFFIXES = (
    "localhost",
    "local",
    "localdomain",
    "lan",
    "home",
    "internal",
    "intranet",
    "corp",
    "home.arpa",
    "arpa",
    "test",
    "example",
    "invalid",
    "onion",
)


class RepoUrlError(ValueError):
    """URL de dépôt refusée. Le message, en français, est destiné à l'utilisateur."""


@dataclass(frozen=True, slots=True)
class RepoUrl:
    """URL de dépôt validée et normalisée (minuscules, sans ``.git`` ni ``/`` final)."""

    scheme: str
    host: str
    owner: str
    repo: str
    insecure: bool = False
    """Vrai pour un hôte de développement (HTTP, port et réseau interne permis)."""
    explicit_port: int | None = None

    @property
    def url(self) -> str:
        """URL canonique, utilisée comme identifiant unique de la pièce."""
        netloc = self.host if self.explicit_port is None else f"{self.host}:{self.explicit_port}"
        return f"{self.scheme}://{netloc}/{self.owner}/{self.repo}"

    @property
    def port(self) -> int:
        """Port de connexion."""
        if self.explicit_port is not None:
            return self.explicit_port
        return 443 if self.scheme == "https" else 80

    @property
    def slug(self) -> str:
        """``hôte/propriétaire/dépôt``."""
        return f"{self.host}/{self.owner}/{self.repo}"


def parse_repo_url(
    raw: str,
    *,
    allowed_hosts: Sequence[str],
    insecure_hosts: Sequence[str] = (),
    blocked_hosts: Sequence[str] = (),
) -> RepoUrl:
    """Valide et normalise une URL de dépôt. Lève :class:`RepoUrlError` sinon."""
    text = _check_text(raw)

    try:
        parts = urlsplit(text)
        port = parts.port
    except ValueError as exc:
        raise RepoUrlError(f"URL illisible : « {text} »") from exc

    host = (parts.hostname or "").lower().rstrip(".")
    insecure = host in {h.lower() for h in insecure_hosts}
    scheme = parts.scheme.lower()

    if scheme != "https" and not (insecure and scheme == "http"):
        raise RepoUrlError("seules les URL https:// sont acceptées")
    if not host or not _HOST_RE.match(host):
        raise RepoUrlError("hôte manquant ou invalide")
    if parts.username is not None or parts.password is not None:
        raise RepoUrlError("l'URL ne doit pas contenir d'identifiants")
    if port is not None and not insecure:
        raise RepoUrlError("l'URL ne doit pas préciser de port")
    if parts.query or parts.fragment or text.endswith(("?", "#")):
        raise RepoUrlError("l'URL ne doit contenir ni paramètres (?) ni fragment (#)")

    if not insecure:
        _check_public_name(host)
        if is_blocked(host, blocked_hosts):
            raise RepoUrlError(f"forge bloquée sur cette plateforme : « {host} »")
        allowed = {h.lower() for h in allowed_hosts}
        if ANY_HOST not in allowed and host not in allowed:
            hosts = ", ".join(sorted(allowed)) or "aucun"
            raise RepoUrlError(f"hôte non autorisé : « {host} ». Hôtes acceptés : {hosts}")

    path = parts.path.rstrip("/")
    path = path.removesuffix(".git")
    segments = [s for s in path.split("/") if s != ""]
    if len(segments) != 2 or "//" in path:
        raise RepoUrlError(
            "chemin attendu : /propriétaire/dépôt, par exemple https://github.com/atelier/cale"
        )
    owner, repo = (s.lower() for s in segments)
    for segment in (owner, repo):
        if segment in {".", ".."} or not _SEGMENT_RE.match(segment):
            raise RepoUrlError(f"nom de propriétaire ou de dépôt invalide : « {segment} »")

    return RepoUrl(
        scheme=scheme, host=host, owner=owner, repo=repo, insecure=insecure, explicit_port=port
    )


def parse_configured_url(raw: str, settings: Settings) -> RepoUrl:
    """Valide l'URL selon la configuration (forges autorisées, bloquées, de développement)."""
    return parse_repo_url(
        raw,
        allowed_hosts=settings.allowed_git_hosts,
        insecure_hosts=settings.insecure_git_hosts,
        blocked_hosts=settings.blocked_git_hosts,
    )


def is_blocked(host: str, blocked_hosts: Sequence[str]) -> bool:
    """Vrai si l'hôte, ou un domaine dont il dépend, est bloqué."""
    for entry in blocked_hosts:
        blocked = entry.lower().strip().rstrip(".")
        if blocked and (host == blocked or host.endswith(f".{blocked}")):
            return True
    return False


def _check_public_name(host: str) -> None:
    """Un nom de domaine public : pas d'adresse IP, pas de nom de réseau local."""
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise RepoUrlError("indiquez le nom de domaine de la forge, pas une adresse IP")
    labels = host.split(".")
    if len(labels) < 2 or not all(_LABEL_RE.match(label) for label in labels):
        raise RepoUrlError(f"nom de domaine invalide : « {host} »")
    if not _TLD_RE.match(labels[-1]):
        raise RepoUrlError(f"nom de domaine invalide : « {host} »")
    if any(host == s or host.endswith(f".{s}") for s in _LOCAL_SUFFIXES):
        raise RepoUrlError(
            f"« {host} » n'est pas un nom de domaine public : la forge doit être accessible "
            "depuis Internet (ou publiez un miroir sur une forge publique)"
        )


def _check_text(raw: str) -> str:
    text = raw.strip()
    if not text:
        raise RepoUrlError("l'URL du dépôt est vide")
    if len(text) > MAX_URL_LENGTH:
        raise RepoUrlError(f"URL trop longue ({MAX_URL_LENGTH} caractères au plus)")
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in text):
        raise RepoUrlError("l'URL ne doit contenir ni espace ni caractère de contrôle")
    if not text.isascii():
        raise RepoUrlError("l'URL doit être en caractères ASCII")
    return text


# --------------------------------------------------------------------------- résolution DNS

Resolver = Callable[[str, int], Awaitable[list[str]]]


async def system_resolver(host: str, port: int) -> list[str]:
    """Adresses IP de l'hôte, via le résolveur du système."""
    loop = asyncio.get_running_loop()
    infos = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return list(dict.fromkeys(str(info[4][0]) for info in infos))


def is_public_address(address: str) -> bool:
    """Vrai si l'adresse est routable sur Internet (ni privée, ni locale, ni réservée)."""
    ip = ipaddress.ip_address(address.split("%", 1)[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


async def resolve_repo_host(repo: RepoUrl, resolver: Resolver = system_resolver) -> str:
    """Résout l'hôte et renvoie l'adresse à utiliser pour le clonage.

    Toutes les adresses doivent être publiques (sauf hôte de développement) :
    un nom qui mélange adresses publiques et privées est refusé.
    """
    try:
        addresses = await resolver(repo.host, repo.port)
    except OSError as exc:
        raise RepoUrlError(f"hôte introuvable : « {repo.host} »") from exc
    if not addresses:
        raise RepoUrlError(f"hôte introuvable : « {repo.host} »")
    if not repo.insecure:
        refused = [a for a in addresses if not is_public_address(a)]
        if refused:
            raise RepoUrlError(
                f"l'hôte « {repo.host} » pointe vers une adresse non publique : refusé"
            )
    ipv4 = [a for a in addresses if ":" not in a]
    return (ipv4 or addresses)[0]

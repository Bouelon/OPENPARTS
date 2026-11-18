"""Jetons aléatoires, empreintes et données signées (sans dépendance externe).

- jeton de session : 32 octets aléatoires dans le cookie ; seule son empreinte
  SHA-256 est stockée en base (une fuite de la base ne donne aucune session) ;
- état OAuth : données JSON signées par HMAC-SHA256 avec ``OPENPARTS_SECRET_KEY``
  et datées, gardées dans un cookie le temps de l'aller-retour vers la forge.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

#: Alphabet des codes de vérification par tag (sans caractères ambigus).
_CODE_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"


def new_token() -> str:
    """Jeton aléatoire, sûr pour une URL ou un cookie."""
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    """Empreinte stockée en base."""
    return hashlib.sha256(token.encode()).hexdigest()


def new_code(length: int = 12) -> str:
    """Code court, lisible, pour un nom de tag git."""
    return "".join(secrets.choice(_CODE_ALPHABET) for _ in range(length))


def pkce_challenge(verifier: str) -> str:
    """Défi PKCE (méthode S256) d'un vérificateur."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def sign(data: dict[str, Any], key: str, *, ttl_s: int, now: float | None = None) -> str:
    """Données signées et datées, sous forme de texte sûr pour un cookie."""
    payload = {**data, "exp": int((now or time.time()) + ttl_s)}
    body = _b64(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode())
    return f"{body}.{_mac(body, key)}"


def unsign(value: str, key: str, *, now: float | None = None) -> dict[str, Any] | None:
    """Données d'origine, ou None si la signature est fausse ou la date dépassée."""
    body, _, mac = value.partition(".")
    if not body or not hmac.compare_digest(mac, _mac(body, key)):
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except (ValueError, binascii.Error):
        return None
    if not isinstance(payload, dict) or payload.get("exp", 0) < (now or time.time()):
        return None
    payload.pop("exp")
    return payload


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _mac(body: str, key: str) -> str:
    return _b64(hmac.new(key.encode(), body.encode(), hashlib.sha256).digest())

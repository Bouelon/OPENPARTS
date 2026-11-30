"""Messages d'erreur de l'API en anglais.

Les messages sont rédigés en français dans le code. Quand la requête préfère
l'anglais (en-tête ``Accept-Language``), le middleware traduit le champ
``detail`` des réponses d'erreur JSON avec la table ci-dessous. Un message
absent de la table reste en français (le test ``test_messages`` vérifie que
chaque message écrit en dur dans le code y figure).
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from starlette.types import ASGIApp, Message, Receive, Scope, Send

Language = Literal["fr", "en"]
SUPPORTED: tuple[Language, ...] = ("fr", "en")
DEFAULT: Language = "fr"

# --------------------------------------------------------------------------- table

#: Messages fixes.
_FIXED: dict[str, str] = {
    "connexion nécessaire": "sign-in required",
    "jeton anti-falsification absent ou invalide": "missing or invalid anti-forgery token",
    "fichier introuvable": "file not found",
    "pièce retirée du catalogue": "part removed from the catalogue",
    "pièce introuvable": "part not found",
    "version introuvable": "version not found",
    "variante introuvable": "variant not found",
    "job introuvable": "job not found",
    "file de tâches indisponible": "task queue unavailable",
    "recherche indisponible": "search unavailable",
    "client HTTP indisponible": "HTTP client unavailable",
    "forge de connexion inconnue": "unknown sign-in forge",
    "aucune gestion ni vérification en cours": "no management or verification in progress",
    "beaucoup de variantes sont en construction : réessayez dans une minute": (
        "many variants are being built: try again in a minute"
    ),
    # Adresse du dépôt
    "l'URL du dépôt est vide": "the repository URL is empty",
    "seules les URL https:// sont acceptées": "only https:// URLs are accepted",
    "hôte manquant ou invalide": "missing or invalid host",
    "l'URL ne doit pas contenir d'identifiants": "the URL must not contain credentials",
    "l'URL ne doit pas préciser de port": "the URL must not specify a port",
    "l'URL ne doit contenir ni paramètres (?) ni fragment (#)": (
        "the URL must not contain parameters (?) or a fragment (#)"
    ),
    "l'URL ne doit contenir ni espace ni caractère de contrôle": (
        "the URL must not contain spaces or control characters"
    ),
    "l'URL doit être en caractères ASCII": "the URL must use ASCII characters",
    "chemin attendu : /propriétaire/dépôt, par exemple https://github.com/atelier/cale": (
        "expected path: /owner/repository, for example https://github.com/atelier/cale"
    ),
    "indiquez le nom de domaine de la forge, pas une adresse IP": (
        "give the domain name of the forge, not an IP address"
    ),
    # Gestion d'une pièce
    "seuls les comptes qui gèrent cette pièce peuvent la retirer": (
        "only accounts that manage this part can remove it"
    ),
    "seuls les comptes qui gèrent cette pièce peuvent la republier": (
        "only accounts that manage this part can republish it"
    ),
    "la pièce est déjà retirée du catalogue": "the part is already removed from the catalogue",
    "la pièce n'est pas retirée": "the part is not removed",
    "indiquez la raison du retrait": "give the reason for the removal",
    "cette pièce a été retirée par l'administration : contactez-la pour la republier": (
        "this part was removed by the administrators: contact them to republish it"
    ),
}

_Q = r"« (?P<{}>.*?) »"  # valeur citée


def _q(name: str) -> str:
    return _Q.format(name)


def _hosts(match: re.Match[str]) -> str:
    hosts = match["hosts"]
    return (
        f"host not allowed: “{match['host']}”. "
        f"Allowed hosts: {'none' if hosts == 'aucun' else hosts}"
    )


#: Messages avec des valeurs : (motif sur le message français entier, traduction).
_Translation = str | Callable[[re.Match[str]], str]

_RAW_PATTERNS: list[tuple[str, _Translation]] = [
    (
        r"trop de requêtes : réessayez dans (?P<s>\d+) s",
        "too many requests: try again in {s} s",
    ),
    # Adresse du dépôt
    (rf"URL illisible : {_q('v')}", "unreadable URL: “{v}”"),
    (
        r"URL trop longue \((?P<n>\d+) caractères au plus\)",
        "URL too long ({n} characters at most)",
    ),
    (
        rf"forge bloquée sur cette plateforme : {_q('v')}",
        "forge blocked on this platform: “{v}”",
    ),
    (rf"hôte non autorisé : {_q('host')}\. Hôtes acceptés : (?P<hosts>.*)", _hosts),
    (
        rf"nom de propriétaire ou de dépôt invalide : {_q('v')}",
        "invalid owner or repository name: “{v}”",
    ),
    (rf"nom de domaine invalide : {_q('v')}", "invalid domain name: “{v}”"),
    (
        rf"{_q('v')} n'est pas un nom de domaine public : la forge doit être accessible "
        r"depuis Internet \(ou publiez un miroir sur une forge publique\)",
        "“{v}” is not a public domain name: the forge must be reachable from the Internet "
        "(or publish a mirror on a public forge)",
    ),
    (rf"hôte introuvable : {_q('v')}", "host not found: “{v}”"),
    (
        rf"l'hôte {_q('v')} pointe vers une adresse non publique : refusé",
        "the host “{v}” points to a non-public address: refused",
    ),
    # Valeurs d'une variante
    (rf"paramètre inconnu : {_q('v')}", "unknown parameter: “{v}”"),
    (rf"{_q('p')} doit être un nombre", "“{p}” must be a number"),
    (rf"{_q('p')} doit être un nombre fini", "“{p}” must be a finite number"),
    (rf"{_q('p')} doit être un nombre entier", "“{p}” must be a whole number"),
    (rf"{_q('p')} doit être au moins (?P<n>.+)", "“{p}” must be at least {n}"),
    (rf"{_q('p')} doit être au plus (?P<n>.+)", "“{p}” must be at most {n}"),
    (rf"{_q('p')} doit valoir oui ou non", "“{p}” must be yes or no"),
    (rf"{_q('p')} doit être un texte", "“{p}” must be a text"),
    (rf"{_q('p')} : (?P<n>\d+) caractères au plus", "“{p}”: {n} characters at most"),
    (
        rf"{_q('p')} ne doit pas contenir de caractère de contrôle",
        "“{p}” must not contain control characters",
    ),
    (
        rf"{_q('p')} ne fait pas partie des choix possibles",
        "“{p}” is not one of the allowed choices",
    ),
]
_PATTERNS: list[tuple[re.Pattern[str], _Translation]] = [
    (re.compile(p, re.DOTALL), t) for p, t in _RAW_PATTERNS
]


def translate(message: str, language: Language) -> str:
    """Message dans la langue demandée ; inchangé si la traduction manque."""
    if language == DEFAULT:
        return message
    fixed = _FIXED.get(message)
    if fixed is not None:
        return fixed
    for pattern, english in _PATTERNS:
        match = pattern.fullmatch(message)
        if match is not None:
            return english(match) if callable(english) else english.format(**match.groupdict())
    return message


# --------------------------------------------------------------------------- langue


def preferred_language(header: str | None) -> Language:
    """Langue préférée parmi celles de l'API, d'après ``Accept-Language`` (français par défaut)."""
    best: tuple[float, int, Language] | None = None
    for position, item in enumerate((header or "").split(",")):
        tag, _, params = item.strip().partition(";")
        base = tag.strip().lower().split("-")[0]
        if base not in SUPPORTED:
            continue
        quality = 1.0
        params = params.strip()
        if params:
            key, _, value = params.partition("=")
            if key.strip() != "q":
                continue
            try:
                quality = float(value)
            except ValueError:
                continue
        if quality <= 0:
            continue
        candidate = (-quality, position, base)
        if best is None or candidate < best:
            best = candidate
    return best[2] if best else DEFAULT


# --------------------------------------------------------------------------- middleware


class ErrorLanguageMiddleware:
    """Traduit le ``detail`` des réponses d'erreur JSON dans la langue de la requête.

    Toutes les réponses d'erreur portent ``Vary: Accept-Language`` ; celles qui sont
    traduites portent aussi ``Content-Language``.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        header = next(
            (v.decode("latin-1") for k, v in scope["headers"] if k == b"accept-language"), None
        )
        language = preferred_language(header)
        start: Message | None = None
        chunks: list[bytes] = []

        async def wrapped(message: Message) -> None:
            nonlocal start
            if message["type"] == "http.response.start":
                if message["status"] < 400:
                    await send(message)
                    return
                headers = [(k, v) for k, v in message.get("headers", []) if k != b"vary"]
                vary = [v for k, v in message.get("headers", []) if k == b"vary"]
                headers.append((b"vary", b", ".join([*vary, b"Accept-Language"])))
                message = {**message, "headers": headers}
                is_json = any(
                    k == b"content-type" and v.startswith(b"application/json") for k, v in headers
                )
                if language == DEFAULT or not is_json:
                    await send(message)
                    return
                start = message
                return
            if start is None:
                await send(message)
                return
            chunks.append(message.get("body", b""))
            if message.get("more_body", False):
                return
            await self._send_translated(start, b"".join(chunks), language, send)

        await self.app(scope, receive, wrapped)

    @staticmethod
    async def _send_translated(start: Message, body: bytes, language: Language, send: Send) -> None:
        headers = list(start["headers"])
        try:
            data = json.loads(body)
        except ValueError:
            data = None
        if isinstance(data, dict) and isinstance(data.get("detail"), str):
            translated = translate(data["detail"], language)
            if translated != data["detail"]:
                body = json.dumps({**data, "detail": translated}, ensure_ascii=False).encode()
                headers = [(k, v) for k, v in headers if k != b"content-length"]
                headers += [
                    (b"content-length", str(len(body)).encode()),
                    (b"content-language", language.encode()),
                ]
        await send({**start, "headers": headers})
        await send({"type": "http.response.body", "body": body, "more_body": False})

"""Messages d'erreur de l'API en anglais (en-tête Accept-Language)."""

from __future__ import annotations

import ast
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI, HTTPException

from openparts.api.messages import ErrorLanguageMiddleware, preferred_language, translate

SOURCES = Path(__file__).resolve().parents[2] / "src" / "openparts"


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (None, "fr"),
        ("", "fr"),
        ("en", "en"),
        ("en-GB,en;q=0.9", "en"),
        ("fr-FR,fr;q=0.9,en;q=0.8", "fr"),
        ("de-DE,en;q=0.5", "en"),
        ("en;q=0.2,fr;q=0.8", "fr"),
        ("de, es", "fr"),
        ("en;q=0", "fr"),
        ("n'importe quoi;;q=x", "fr"),
    ],
)
def test_langue_preferee(header: str | None, expected: str) -> None:
    assert preferred_language(header) == expected


@pytest.mark.parametrize(
    ("french", "english"),
    [
        ("pièce introuvable", "part not found"),
        ("connexion nécessaire", "sign-in required"),
        ("trop de requêtes : réessayez dans 42 s", "too many requests: try again in 42 s"),
        ("« largeur » doit être au moins 2.5", "“largeur” must be at least 2.5"),
        ("« texte » : 200 caractères au plus", "“texte”: 200 characters at most"),
        ("paramètre inconnu : « hauteur »", "unknown parameter: “hauteur”"),
        (
            "hôte non autorisé : « example.org ». Hôtes acceptés : codeberg.org, github.com",
            "host not allowed: “example.org”. Allowed hosts: codeberg.org, github.com",
        ),
        (
            "hôte non autorisé : « example.org ». Hôtes acceptés : aucun",
            "host not allowed: “example.org”. Allowed hosts: none",
        ),
        (
            "« forge.lan » n'est pas un nom de domaine public : la forge doit être accessible "
            "depuis Internet (ou publiez un miroir sur une forge publique)",
            "“forge.lan” is not a public domain name: the forge must be reachable from the "
            "Internet (or publish a mirror on a public forge)",
        ),
    ],
)
def test_traductions(french: str, english: str) -> None:
    assert translate(french, "en") == english
    assert translate(french, "fr") == french


def test_message_inconnu_inchange() -> None:
    assert translate("message jamais vu", "en") == "message jamais vu"


def _literal_messages() -> set[str]:
    """Messages en dur des erreurs destinées aux utilisateurs (HTTPException et erreurs métier)."""
    errors = {
        "HTTPException",
        "RepoUrlError",
        "VariantError",
        "OwnershipError",
        "NotManagerError",
    }
    found: set[str] = set()
    for path in SOURCES.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
            if name not in errors:
                continue
            for arg in [*node.args, *(k.value for k in node.keywords if k.arg == "detail")]:
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    found.add(arg.value)
    found.add("pièce retirée du catalogue")  # HIDDEN_MESSAGE, passé par une constante
    return found


def test_chaque_message_en_dur_a_sa_traduction() -> None:
    messages = _literal_messages()
    assert len(messages) > 25, messages
    missing = sorted(m for m in messages if translate(m, "en") == m)
    assert missing == []


@pytest.fixture
def app() -> FastAPI:
    app = FastAPI()

    @app.get("/introuvable")
    async def introuvable() -> None:
        raise HTTPException(404, "pièce introuvable")

    @app.get("/ok")
    async def ok() -> dict[str, str]:
        return {"detail": "pièce introuvable"}

    app.add_middleware(ErrorLanguageMiddleware)
    return app


async def test_le_middleware_traduit_les_erreurs_en_anglais(app: FastAPI) -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://api.test") as client:
        en = await client.get("/introuvable", headers={"Accept-Language": "en"})
        fr = await client.get("/introuvable", headers={"Accept-Language": "fr"})
        neutral = await client.get("/introuvable")
        success = await client.get("/ok", headers={"Accept-Language": "en"})
    assert (en.status_code, en.json()) == (404, {"detail": "part not found"})
    assert en.headers["content-language"] == "en"
    assert int(en.headers["content-length"]) == len(en.content)
    assert "accept-language" in en.headers["vary"].lower()
    assert fr.json() == {"detail": "pièce introuvable"}
    assert "accept-language" in fr.headers["vary"].lower()
    assert neutral.json() == {"detail": "pièce introuvable"}
    assert success.json() == {"detail": "pièce introuvable"}
    assert "content-language" not in success.headers

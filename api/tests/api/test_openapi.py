"""Qualité du contrat OpenAPI (utilisé pour générer le client du site)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from openparts.api.app import create_app
from openparts.api.deps import Resources
from openparts.api.openapi import render_openapi
from tests.helpers import make_settings

SPEC = Path(__file__).resolve().parents[3] / "spec" / "openapi.json"


@pytest.fixture(scope="module")
def schema() -> dict[str, Any]:
    return create_app(resources=Resources(settings=make_settings())).openapi()


def operations(schema: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    return [
        (path, method, operation)
        for path, item in schema["paths"].items()
        for method, operation in item.items()
    ]


def test_chaque_operation_est_documentee(schema: dict[str, Any]) -> None:
    declared_tags = {tag["name"] for tag in schema["tags"]}
    for path, method, operation in operations(schema):
        where = f"{method.upper()} {path}"
        assert operation.get("summary"), where
        assert operation.get("description"), where
        assert operation.get("tags"), where
        assert set(operation["tags"]) <= declared_tags, where


def test_identifiants_d_operation_lisibles_et_uniques(schema: dict[str, Any]) -> None:
    ids = [operation["operationId"] for _, _, operation in operations(schema)]
    assert len(ids) == len(set(ids))
    assert all(re.fullmatch(r"[a-z]+(_[a-z]+)*", i) for i in ids), ids
    assert {"list_pieces", "get_piece", "search", "download_file", "add_piece", "get_job"} <= set(
        ids
    )


def test_reponses_d_erreur_documentees(schema: dict[str, Any]) -> None:
    for path, method, operation in operations(schema):
        if "{" in path and method == "get" and not path.startswith("/health"):
            assert "404" in operation["responses"], f"{method.upper()} {path}"


def test_le_contrat_publie_est_a_jour() -> None:
    assert SPEC.read_text(encoding="utf-8") == render_openapi(), "lancez « make openapi »"


def test_contrat_json_valide() -> None:
    assert json.loads(render_openapi())["info"]["title"] == "OpenParts"


async def test_documentation_sous_un_prefixe() -> None:
    import httpx  # noqa: PLC0415

    # Le préfixe est fourni par le serveur (UVICORN_ROOT_PATH=/api derrière Caddy).
    app = create_app(resources=Resources(settings=make_settings()))
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app, root_path="/api")
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            page = await client.get("/docs")
    assert page.status_code == 200
    assert "/api/openapi.json" in page.text

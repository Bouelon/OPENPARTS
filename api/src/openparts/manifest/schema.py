"""Export du JSON Schema du manifeste (``spec/piece.schema.json``)."""

from __future__ import annotations

import copy
import json
from typing import Any

from openparts.manifest.model import _AUTHOR_STRING_SCHEMA, Manifest

SCHEMA_ID = "https://openparts.dev/spec/piece.schema.json"
SCHEMA_DIALECT = "https://json-schema.org/draft/2020-12/schema"


def manifest_json_schema() -> dict[str, Any]:
    """JSON Schema (draft 2020-12) du manifeste, généré depuis le modèle Pydantic."""
    schema = Manifest.model_json_schema(mode="validation")
    # La forme courte « Nom <courriel> » des auteurs est acceptée par le chargeur :
    # le schéma doit l'accepter aussi, pour que les éditeurs ne la signalent pas.
    authors = schema["properties"]["authors"]
    authors["items"] = {"anyOf": [copy.deepcopy(_AUTHOR_STRING_SCHEMA), authors["items"]]}
    return {
        "$schema": SCHEMA_DIALECT,
        "$id": SCHEMA_ID,
        **schema,
        "description": (
            "Manifeste placé à la racine du dépôt git d'une pièce imprimable. "
            "Documentation : spec/README.md"
        ),
    }


def render_schema() -> str:
    """Texte exact du fichier ``spec/piece.schema.json`` (stable, terminé par un saut de ligne)."""
    return json.dumps(manifest_json_schema(), indent=2, ensure_ascii=False) + "\n"

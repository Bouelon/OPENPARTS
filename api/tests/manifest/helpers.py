"""Outils communs aux tests du manifeste."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from openparts.manifest import Manifest
from openparts.manifest.errors import format_location, translate_error

BASE: dict[str, Any] = {
    "name": "Cale de porte",
    "version": "1.0.0",
    "license": "CC0-1.0",
    "description": "Une cale de porte.",
    "entrypoint": "cale.scad",
    "authors": ["Camille Martin"],
}


def validate(**overrides: Any) -> Manifest:
    """Valide BASE complété des champs donnés."""
    return Manifest.model_validate({**BASE, **overrides})


def issues_of(data: dict[str, Any]) -> list[tuple[str, str]]:
    """Liste (emplacement, message traduit) des erreurs de validation."""
    try:
        Manifest.model_validate(data)
    except ValidationError as exc:
        return [(format_location(tuple(e["loc"])), translate_error(e)) for e in exc.errors()]
    raise AssertionError("le manifeste aurait dû être refusé")

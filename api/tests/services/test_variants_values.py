"""Valeurs d'une variante : contrôlées selon le manifeste, normalisées pour le cache."""

from __future__ import annotations

from typing import Any

import pytest

from openparts.manifest import Manifest
from openparts.services.artifacts import parameters_hash
from openparts.services.variants import VariantError, reference_hash, resolve_parameters

MANIFEST = Manifest.model_validate(
    {
        "name": "Boîte",
        "version": "1.0.0",
        "license": "CC0-1.0",
        "description": "Une boîte.",
        "entrypoint": "main.scad",
        "authors": [{"name": "Camille"}],
        "parameters": [
            {"name": "largeur", "type": "number", "default": 40, "min": 10, "max": 200},
            {"name": "epaisseur", "type": "number", "default": 1.6},
            {"name": "cases", "type": "integer", "default": 2, "min": 1, "max": 8},
            {"name": "couvercle", "type": "boolean", "default": True},
            {"name": "etiquette", "type": "string", "default": "vis"},
            {"name": "forme", "type": "enum", "default": "carre", "choices": ["carre", "rond"]},
            {"name": "pas", "type": "enum", "default": 2, "choices": [1, 2, 5]},
        ],
    }
)


def test_valeurs_completes() -> None:
    params = resolve_parameters(MANIFEST, {"largeur": 60, "couvercle": False})
    assert params == {
        "largeur": 60,
        "epaisseur": 1.6,
        "cases": 2,
        "couvercle": False,
        "etiquette": "vis",
        "forme": "carre",
        "pas": 2,
    }


@pytest.mark.parametrize(
    "values",
    [
        {},
        {"largeur": 40},
        {"largeur": 40.0},  # même valeur, autre écriture
        {"epaisseur": 1.60001},  # arrondi à 4 décimales
        {"cases": 2.0},
        {"pas": 2.0},
    ],
)
def test_valeurs_par_defaut_designent_la_version(values: dict[str, Any]) -> None:
    params = resolve_parameters(MANIFEST, values)
    assert parameters_hash(params) == reference_hash(MANIFEST)


def test_normalisation_pour_le_cache() -> None:
    first = resolve_parameters(MANIFEST, {"largeur": 60.0, "epaisseur": 2.000001})
    second = resolve_parameters(MANIFEST, {"largeur": 60, "epaisseur": 2})
    assert parameters_hash(first) == parameters_hash(second)
    assert first["largeur"] == 60
    assert isinstance(first["largeur"], int)


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({"hauteur": 3}, "paramètre inconnu : « hauteur »"),
        ({"largeur": 5}, "au moins 10"),
        ({"largeur": 500}, "au plus 200"),
        ({"largeur": "60"}, "doit être un nombre"),
        ({"largeur": True}, "doit être un nombre"),
        ({"largeur": float("nan")}, "nombre fini"),
        ({"cases": 2.5}, "nombre entier"),
        ({"cases": 9}, "au plus 8"),
        ({"couvercle": 1}, "oui ou non"),
        ({"etiquette": 3}, "doit être un texte"),
        ({"etiquette": "x" * 201}, "200 caractères"),
        ({"etiquette": "a\nb"}, "caractère de contrôle"),
        ({"forme": "triangle"}, "choix possibles"),
        ({"pas": 3}, "choix possibles"),
        ({"pas": True}, "choix possibles"),
    ],
)
def test_valeurs_refusees(values: dict[str, Any], message: str) -> None:
    with pytest.raises(VariantError, match=message):
        resolve_parameters(MANIFEST, values)

"""Les exemples de spec/examples servent à la fois de documentation et de tests.

Chaque fichier invalide décrit en commentaire les erreurs attendues :

    # attendu: ligne 8, licence : champ inconnu
    # attendu: 4 erreurs
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from ruamel.yaml import YAML

from openparts.manifest import ManifestError, load_manifest_file, render_schema

SPEC_DIR = Path(__file__).resolve().parents[3] / "spec"
VALID = sorted((SPEC_DIR / "examples" / "valid").glob("*.yaml"))
INVALID = sorted((SPEC_DIR / "examples" / "invalid").glob("*.yaml"))
EXPECTED_RE = re.compile(r"^# attendu: (.+)$", re.MULTILINE)
COUNT_RE = re.compile(r"^(\d+) erreurs?$")


def _ids(paths: list[Path]) -> list[str]:
    return [p.stem for p in paths]


def test_des_exemples_existent() -> None:
    assert len(VALID) >= 2
    assert len(INVALID) >= 5


@pytest.mark.parametrize("path", VALID, ids=_ids(VALID))
def test_exemple_valide(path: Path) -> None:
    manifest = load_manifest_file(path)
    assert manifest.name


@pytest.mark.parametrize("path", INVALID, ids=_ids(INVALID))
def test_exemple_invalide(path: Path) -> None:
    expectations = EXPECTED_RE.findall(path.read_text(encoding="utf-8"))
    assert expectations, f"{path.name} doit décrire l'erreur attendue (« # attendu: … »)"

    with pytest.raises(ManifestError) as caught:
        load_manifest_file(path)
    message = str(caught.value)

    for expected in expectations:
        count = COUNT_RE.match(expected)
        if count:
            assert len(caught.value.issues) == int(count.group(1)), message
        else:
            assert expected in message, f"« {expected} » absent de :\n{message}"


def test_le_schema_publie_est_a_jour() -> None:
    published = (SPEC_DIR / "piece.schema.json").read_text(encoding="utf-8")
    assert published == render_schema(), (
        "spec/piece.schema.json est périmé : lancez « make schema »"
    )


def test_le_schema_est_un_json_schema_valide() -> None:
    schema = json.loads(render_schema())
    Draft202012Validator.check_schema(schema)


@pytest.mark.parametrize("path", VALID, ids=_ids(VALID))
def test_les_exemples_valides_respectent_le_schema(path: Path) -> None:
    schema = json.loads(render_schema())
    data = YAML(typ="safe").load(path.read_text(encoding="utf-8"))
    errors = list(Draft202012Validator(schema).iter_errors(data))
    assert errors == []

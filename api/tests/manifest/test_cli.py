"""Commande openparts-manifest."""

from __future__ import annotations

from pathlib import Path

import pytest

from openparts.manifest import render_schema
from openparts.manifest.cli import main

EXAMPLES = Path(__file__).resolve().parents[3] / "spec" / "examples"


def test_validate_succes(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["validate", str(EXAMPLES / "valid" / "minimal.yaml")]) == 0
    assert "valide (Cale de porte 1.0.0)" in capsys.readouterr().out


def test_validate_echec(capsys: pytest.CaptureFixture[str]) -> None:
    path = EXAMPLES / "invalid" / "faute-de-frappe.yaml"
    assert main(["validate", str(path)]) == 1
    err = capsys.readouterr().err
    assert err.startswith(f"{path} : 1 erreur")
    assert "licence : champ inconnu" in err


def test_validate_fichier_absent(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["validate", str(tmp_path / "absent.yaml")]) == 1
    assert "lecture impossible" in capsys.readouterr().err


def test_export_schema(tmp_path: Path) -> None:
    output = tmp_path / "schema.json"
    assert main(["export-schema", str(output), "--check"]) == 1
    assert main(["export-schema", str(output)]) == 0
    assert output.read_text(encoding="utf-8") == render_schema()
    assert main(["export-schema", str(output), "--check"]) == 0


def test_export_schema_sur_la_sortie_standard(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["export-schema"]) == 0
    assert capsys.readouterr().out == render_schema()

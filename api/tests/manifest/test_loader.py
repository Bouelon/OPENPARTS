"""Lecture sûre du YAML : limites, constructions dangereuses, numéros de ligne."""

from __future__ import annotations

from pathlib import Path

import pytest

from openparts.manifest import MAX_MANIFEST_BYTES, ManifestError, load_manifest, load_manifest_file

VALID = """\
name: Cale de porte
version: 1.0.0
license: CC0-1.0
description: Une cale.
entrypoint: cale.scad
authors:
  - Camille
"""


def _error(content: str | bytes) -> ManifestError:
    with pytest.raises(ManifestError) as caught:
        load_manifest(content)
    return caught.value


def test_lecture_texte_et_octets() -> None:
    assert load_manifest(VALID).name == "Cale de porte"
    assert load_manifest(VALID.encode()).name == "Cale de porte"
    assert load_manifest(b"\xef\xbb\xbf" + VALID.encode()).name == "Cale de porte"  # BOM


def test_lecture_depuis_un_fichier(tmp_path: Path) -> None:
    path = tmp_path / "piece.yaml"
    path.write_text(VALID, encoding="utf-8")
    assert load_manifest_file(path).version == "1.0.0"


def test_fichier_trop_gros(tmp_path: Path) -> None:
    content = VALID + "#" * MAX_MANIFEST_BYTES
    assert "trop volumineux" in str(_error(content))
    path = tmp_path / "piece.yaml"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ManifestError, match="trop volumineux"):
        load_manifest_file(path)


@pytest.mark.parametrize(
    ("content", "expected", "line"),
    [
        ("", "le fichier est vide", None),
        ("   \n\n", "le fichier est vide", None),
        (b"\xff\xfe\x00", "UTF-8", None),
        ("- a\n- b\n", "doit contenir un objet", 1),
        ("juste du texte", "doit contenir un objet", 1),
        (VALID + "name: Doublon\n", "clé « name » présente deux fois", 8),
        (VALID + "tags: [a\n", "YAML invalide", 9),
        (VALID + "\tdescription: x\n", "YAML invalide", 8),
        (VALID + "---\nname: autre\n", "un seul document YAML", 8),
        (VALID + "x: &a 1\ny: *a\n", "ancres et alias", 8),
        (VALID + "x: !!python/object/apply:os.system [ls]\n", "étiquettes YAML", 8),
        (VALID + "x: !perso 1\n", "étiquettes YAML", 8),
        (VALID + "x: " + "[" * 20 + "]" * 20 + "\n", "imbrication trop profonde", 8),
    ],
)
def test_yaml_refuse(content: str | bytes, expected: str, line: int | None) -> None:
    error = _error(content)
    [issue] = error.issues
    assert expected in issue.message
    assert issue.line == line


def test_bombe_yaml_refusee_sans_expansion() -> None:
    bomb = 'a: &a ["x","x","x","x","x","x","x","x","x"]\n' + "".join(
        f"{chr(98 + i)}: &{chr(98 + i)} [*{chr(97 + i)},*{chr(97 + i)},*{chr(97 + i)}]\n"
        for i in range(8)
    )
    assert "ancres et alias" in str(_error(bomb))


def test_dates_et_booleens_yaml_12() -> None:
    # YAML 1.2 : « yes » et « on » sont des textes, pas des booléens.
    manifest = load_manifest(VALID.replace("name: Cale de porte", "name: yes"))
    assert manifest.name == "yes"
    error = _error(VALID.replace("version: 1.0.0", "version: 2024-01-01"))
    assert "version invalide : « 2024-01-01 »" in str(error)


def test_ligne_d_un_champ_imbrique() -> None:
    content = VALID + "print:\n  layer_height_mm: 0.2\n  infill_percent: 150\n"
    [issue] = _error(content).issues
    assert (issue.path, issue.line) == ("print.infill_percent", 10)


def test_ligne_d_un_champ_manquant_dans_une_liste() -> None:
    content = VALID + "parameters:\n  - name: largeur\n    type: number\n"
    [issue] = _error(content).issues
    assert (issue.path, issue.line) == ("parameters[0].default", 9)
    assert issue.message == "champ obligatoire manquant"


def test_nom_de_source_dans_le_message() -> None:
    with pytest.raises(ManifestError) as caught:
        load_manifest("", source="exemple/piece.yaml")
    assert str(caught.value).startswith("exemple/piece.yaml : 1 erreur")

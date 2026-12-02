"""Règles de validation du modèle de manifeste."""

from __future__ import annotations

from typing import Any

import pytest
import semver

from openparts.manifest import (
    Manifest,
    ManifestError,
    Material,
    ParameterType,
    RecommendedBy,
    Supports,
    load_manifest,
)
from tests.manifest.helpers import BASE, issues_of, validate


def test_manifeste_minimal() -> None:
    manifest = Manifest.model_validate(BASE)
    assert manifest.parameters == []
    assert manifest.material == []
    assert manifest.tags == []
    assert manifest.print is None
    assert manifest.forked_from is None


def test_le_manifeste_est_immuable() -> None:
    manifest = Manifest.model_validate(BASE)
    with pytest.raises(ValueError, match="frozen"):
        manifest.name = "autre"  # type: ignore[misc]


@pytest.mark.parametrize(
    "field", ["name", "version", "license", "description", "entrypoint", "authors"]
)
def test_champs_obligatoires(field: str) -> None:
    data = {k: v for k, v in BASE.items() if k != field}
    assert (field, "champ obligatoire manquant") in issues_of(data)


def test_champ_inconnu_refuse_y_compris_imbrique() -> None:
    issues = issues_of({**BASE, "colour": "rouge", "print": {"vitesse": 50}})
    assert ("colour", "champ inconnu (vérifiez l'orthographe ; voir spec/README.md)") in issues
    assert any(path == "print.vitesse" for path, _ in issues)


@pytest.mark.parametrize("value", ["", "   ", "deux\nlignes"])
def test_nom_invalide(value: str) -> None:
    assert any(path == "name" for path, _ in issues_of({**BASE, "name": value}))


def test_les_espaces_superflus_sont_retires() -> None:
    manifest = validate(name="  Cale  ", description="  Une cale.  ")
    assert manifest.name == "Cale"
    assert manifest.description == "Une cale."


# --------------------------------------------------------------------------- version


@pytest.mark.parametrize("value", ["0.1.0", "1.0.0", "2.3.4-beta.1", "1.0.0+build.5"])
def test_version_semver_valide(value: str) -> None:
    manifest = validate(version=value)
    assert manifest.semver == semver.Version.parse(value)


@pytest.mark.parametrize("value", ["1.0", "1", "01.0.0", "1.0.0.0", "latest", ""])
def test_version_semver_invalide(value: str) -> None:
    [(path, message)] = issues_of({**BASE, "version": value})
    assert path == "version"
    assert "version invalide" in message


def test_version_prefixee_par_v_suggere_la_correction() -> None:
    [(_, message)] = issues_of({**BASE, "version": "v1.2.3"})
    assert "« 1.2.3 »" in message


def test_version_numerique_explique_les_guillemets() -> None:
    [(_, message)] = issues_of({**BASE, "version": 1.5})
    assert "doit être un texte" in message
    assert "guillemets" in message


# --------------------------------------------------------------------------- licence


def test_licence_normalisee() -> None:
    assert validate(license="cc-by-sa-4.0").license == "CC-BY-SA-4.0"
    assert validate(license="mit or apache-2.0").license == "MIT OR Apache-2.0"


def test_licence_libre_ou_non_commerciale() -> None:
    assert validate(license="MIT").license_is_free is True
    assert validate(license="CC-BY-NC-4.0").license_is_free is False
    assert validate(license="MIT OR CC-BY-NC-4.0").license_is_free is True


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("Libre", "identifiant SPDX inconnu"),
        ("CC-BY-ND-4.0", "licence non acceptée"),
        ("Proprietary", "identifiant SPDX inconnu"),
        ("MIT AND", "mal formée"),
        ("(MIT", "mal formée"),
        ("", "vide"),
    ],
)
def test_licence_refusee(value: str, expected: str) -> None:
    [(path, message)] = issues_of({**BASE, "license": value})
    assert path == "license"
    assert expected in message


# --------------------------------------------------------------------------- point d'entrée


@pytest.mark.parametrize(
    ("value", "normalized"),
    [
        ("main.scad", "main.scad"),
        ("src/main.scad", "src/main.scad"),
        ("./src/a.scad", "src/a.scad"),
    ],
)
def test_point_d_entree_valide(value: str, normalized: str) -> None:
    assert validate(entrypoint=value).entrypoint == normalized


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("/etc/main.scad", "relatif"),
        ("../main.scad", "sortir du dépôt"),
        ("src/../../main.scad", "sortir du dépôt"),
        ("src\\main.scad", "séparateur"),
        ("main.py", "fichier OpenSCAD"),
        ("main.SCAD", "fichier OpenSCAD"),
        ("main.stl", "fichier OpenSCAD"),
    ],
)
def test_point_d_entree_invalide(value: str, expected: str) -> None:
    [(path, message)] = issues_of({**BASE, "entrypoint": value})
    assert path == "entrypoint"
    assert expected in message


# --------------------------------------------------------------------------- auteurs


def test_auteurs_forme_courte_et_objet() -> None:
    manifest = validate(
        authors=[
            "Camille Martin",
            "Ada Lovelace <ada@example.org>",
            {"name": "Atelier", "url": "https://atelier.example.org"},
        ]
    )
    first, second, third = manifest.authors
    assert (first.name, first.email) == ("Camille Martin", None)
    assert (second.name, second.email) == ("Ada Lovelace", "ada@example.org")
    assert third.url == "https://atelier.example.org"


@pytest.mark.parametrize(
    ("author", "expected"),
    [
        ("<ada@example.org>", "auteur illisible"),
        ("Ada <pas-un-courriel>", "adresse électronique invalide"),
        ({"name": "Ada", "url": "http://ada.example.org"}, "https://"),
        ({"name": "Ada", "role": "dessin"}, "champ inconnu"),
        (42, "doit être un objet"),
    ],
)
def test_auteur_invalide(author: Any, expected: str) -> None:
    issues = issues_of({**BASE, "authors": [author]})
    assert any(path.startswith("authors[0]") and expected in msg for path, msg in issues), issues


def test_au_moins_un_auteur() -> None:
    assert ("authors", "doit contenir au moins 1 élément") in issues_of({**BASE, "authors": []})


# --------------------------------------------------------------------------- paramètres


def _param(**overrides: Any) -> dict[str, Any]:
    return {"name": "largeur", "type": "number", "default": 10, **overrides}


def test_parametres_de_chaque_type() -> None:
    manifest = validate(
        parameters=[
            _param(min=1, max=100, description="Largeur, en mm"),
            _param(name="n", type="integer", default=3, min=1, max=8),
            _param(name="arrondi", type="boolean", default=False),
            _param(name="texte", type="string", default="OpenParts"),
            _param(name="mode", type="enum", choices=["a", "b", 3], default=3),
        ]
    )
    assert [p.type for p in manifest.parameters] == list(ParameterType)
    assert manifest.default_parameters() == {
        "largeur": 10,
        "n": 3,
        "arrondi": False,
        "texte": "OpenParts",
        "mode": 3,
    }


def test_un_nombre_accepte_un_entier_et_un_decimal() -> None:
    manifest = validate(parameters=[_param(default=2.5, min=0, max=10.5)])
    assert manifest.parameters[0].default == 2.5


@pytest.mark.parametrize(
    ("param", "expected"),
    [
        (_param(name="2d"), "nom de paramètre invalide"),
        (_param(name="largeur-totale"), "nom de paramètre invalide"),
        (_param(name="module"), "mot réservé"),
        (_param(type="couleur"), "valeur non permise"),
        (_param(default="10"), "doit être de type number"),
        (_param(default=True), "doit être de type number"),
        (_param(default=float("nan")), "doit être de type number"),
        (_param(type="integer", default=2.5), "doit être de type integer"),
        (_param(type="boolean", default="oui"), "doit être de type boolean"),
        (_param(type="string", default=3), "doit être de type string"),
        (_param(min=20), "inférieure à min (20)"),
        (_param(max=5), "supérieure à max (5)"),
        (_param(min=50, max=30), "min doit être inférieur ou égal à max (50 > 30)"),
        (_param(min="0"), "« min » doit être de type number"),
        (_param(type="boolean", default=True, min=0), "« min » n'a de sens que"),
        (_param(type="string", default="a", choices=["a"]), "réservé au type enum"),
        (_param(type="enum", default="a"), "liste « choices » non vide"),
        (_param(type="enum", default="a", choices=[]), "liste « choices » non vide"),
        (_param(type="enum", default="a", choices=["a", "a"]), "doublons"),
        (_param(type="enum", default="a", choices=["a", [1]]), "texte ou un nombre"),
        (_param(type="enum", default="c", choices=["a", "b"]), "ne fait pas partie des choix"),
        (_param(unite="mm"), "champ inconnu"),
    ],
)
def test_parametre_invalide(param: dict[str, Any], expected: str) -> None:
    issues = issues_of({**BASE, "parameters": [param]})
    assert any(path.startswith("parameters[0]") and expected in msg for path, msg in issues), issues


def test_noms_de_parametres_uniques() -> None:
    issues = issues_of({**BASE, "parameters": [_param(), _param()]})
    assert ("", "paramètre déclaré deux fois : « largeur »") in issues


# --------------------------------------------------------------------------- impression


def test_matieres_et_reglages_d_impression() -> None:
    manifest = validate(
        material=["PETG", "PLA"],
        tolerance_mm=0.2,
        print={"layer_height_mm": 0.2, "infill_percent": 20, "supports": "buildplate"},
    )
    assert manifest.material == [Material.PETG, Material.PLA]
    assert manifest.print is not None
    assert manifest.print.supports is Supports.BUILDPLATE


@pytest.mark.parametrize(
    ("overrides", "path", "expected"),
    [
        ({"material": ["pla"]}, "material", "vouliez-vous dire « PLA »"),
        ({"material": ["Bois"]}, "material", "matière inconnue"),
        ({"material": ["PLA", "PLA"]}, "material", "doublons"),
        ({"material": "PLA"}, "material", "doit être une liste"),
        ({"tolerance_mm": 0}, "tolerance_mm", "strictement supérieur à 0"),
        ({"tolerance_mm": 10}, "tolerance_mm", "inférieur ou égal à 5"),
        ({"print": {"layer_height_mm": 0}}, "print.layer_height_mm", "strictement supérieur"),
        ({"print": {"infill_percent": 120}}, "print.infill_percent", "inférieur ou égal à 100"),
        ({"print": {"infill_percent": 20.5}}, "print.infill_percent", "doit être un entier"),
        ({"print": {"supports": "parfois"}}, "print.supports", "valeur non permise"),
        ({"print": {"supports": True}}, "print.supports", "valeur non permise"),
    ],
)
def test_impression_invalide(overrides: dict[str, Any], path: str, expected: str) -> None:
    issues = issues_of({**BASE, **overrides})
    assert any(p == path and expected in msg for p, msg in issues), issues


# --------------------------------------------------------------------------- tags, fork


def test_tags_valides() -> None:
    assert validate(tags=["rangement", "impression-3d", "m3"]).tags == [
        "rangement",
        "impression-3d",
        "m3",
    ]


@pytest.mark.parametrize(
    ("tags", "expected"),
    [
        (["Rangement"], "proposition : « rangement »"),
        (["mot clé"], "proposition : « mot-cl »"),
        (["-debut"], "mot-clé invalide"),
        (["x" * 33], "mot-clé invalide"),
        (["a", "a"], "doublons"),
        ([f"t{i}" for i in range(21)], "trop d'éléments : 20 au plus"),
    ],
)
def test_tags_invalides(tags: list[str], expected: str) -> None:
    issues = issues_of({**BASE, "tags": tags})
    assert any(expected in msg for _, msg in issues), issues


def test_forked_from() -> None:
    assert validate(forked_from="https://github.com/a/b").forked_from == "https://github.com/a/b"
    for value in ["http://github.com/a/b", "git@github.com:a/b.git", "https://u:p@github.com/a/b"]:
        issues = issues_of({**BASE, "forked_from": value})
        assert [p for p, _ in issues] == ["forked_from"], (value, issues)


def test_image_de_la_piece() -> None:
    assert validate().image is None
    assert validate(image="photos/Cale.JPG").image == "photos/Cale.JPG"
    for value in ["../cale.png", "/cale.png", "cale.gif", "cale.svg", "photos\\cale.png"]:
        issues = issues_of({**BASE, "image": value})
        assert [p for p, _ in issues] == ["image"], (value, issues)


def test_auteur_des_recommandations() -> None:
    assert validate().recommendations_by == RecommendedBy.AUTHOR
    copie = validate(forked_from="https://github.com/a/b")
    assert copie.recommended_by is None
    assert copie.recommendations_by == RecommendedBy.MAINTAINER
    declare = validate(forked_from="https://github.com/a/b", recommended_by="author")
    assert declare.recommendations_by == RecommendedBy.AUTHOR
    assert validate(recommended_by="maintainer").recommendations_by == RecommendedBy.MAINTAINER
    issues = issues_of({**BASE, "recommended_by": "moi"})
    assert [p for p, _ in issues] == ["recommended_by"]


# --------------------------------------------------------------------------- traductions


def test_traductions_facultatives() -> None:
    assert Manifest.model_validate(BASE).translations == {}
    manifest = validate(
        translations={
            "en": {"name": "Door wedge", "description": "  A door wedge.  "},
            "de": {"name": "Türkeil"},
        }
    )
    assert manifest.translations["en"].name == "Door wedge"
    assert manifest.translations["en"].description == "A door wedge."
    assert manifest.translations["de"].description is None


@pytest.mark.parametrize(
    ("translations", "expected"),
    [
        ({"EN": {"name": "Wedge"}}, "code de langue invalide : « EN »"),
        ({"en-GB": {"name": "Wedge"}}, "proposition : « en »"),
        ({"english": {"name": "Wedge"}}, "code de langue invalide"),
        ({"en": {}}, "au moins le nom ou la description"),
        ({"en": {"name": "Wedge", "title": "x"}}, "champ inconnu"),
        ({"en": {"name": "Ligne 1\nLigne 2"}}, "translations.en.name"),
        ({"en": {"name": "x" * 101}}, "translations.en.name"),
        ({"en": {"description": "x" * 2001}}, "translations.en.description"),
        ({f"l{chr(97 + i)}": {"name": "x"} for i in range(21)}, "20 au plus"),
    ],
)
def test_traductions_invalides(translations: dict[str, Any], expected: str) -> None:
    issues = issues_of({**BASE, "translations": translations})
    assert any(expected in p or expected in msg for p, msg in issues), issues


# --------------------------------------------------------------------------- erreurs


def test_toutes_les_erreurs_sont_listees_avec_ligne() -> None:
    text = "\n".join(
        [
            "name: Pièce",
            "version: 1.0",
            "license: MIT",
            "description: Test",
            "entrypoint: main.py",
            "authors: [Camille]",
        ]
    )
    with pytest.raises(ManifestError) as caught:
        load_manifest(text)
    error = caught.value
    assert [(i.path, i.line) for i in error.issues] == [("version", 2), ("entrypoint", 5)]
    assert str(error).splitlines()[0] == "piece.yaml : 2 erreurs"
    assert str(error).splitlines()[1].startswith("  - piece.yaml, ligne 2, version : ")
    assert error.issues[0].to_dict() == {
        "path": "version",
        "line": 2,
        "message": error.issues[0].message,
    }

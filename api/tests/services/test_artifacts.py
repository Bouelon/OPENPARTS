"""Conventions de nommage des fichiers produits."""

from __future__ import annotations

from openparts.db.models import ArtifactKind
from openparts.services.artifacts import (
    BUILD_OUTPUTS,
    download_filename,
    parameters_hash,
    storage_key,
)


def test_empreinte_des_parametres_canonique() -> None:
    first = parameters_hash({"largeur": 40, "texte": "é", "actif": True})
    second = parameters_hash({"actif": True, "texte": "é", "largeur": 40})
    assert first == second
    assert len(first) == 64
    assert parameters_hash({"largeur": 41}) != parameters_hash({"largeur": 40})
    assert parameters_hash({}) == parameters_hash({})


def test_cle_de_stockage() -> None:
    key = storage_key("p", "v", "h" * 64, ArtifactKind.THREEMF)
    assert key == f"pieces/p/v/{'h' * 64}/piece.3mf"


def test_nom_de_telechargement() -> None:
    assert download_filename("cale", "v1.0.0", ArtifactKind.STL) == "cale-v1.0.0.stl"
    assert download_filename("cale", "1.0.0", ArtifactKind.PNG) == "cale-1.0.0-vignette.png"


def test_sorties_du_build() -> None:
    assert [o.kind for o in BUILD_OUTPUTS] == [
        ArtifactKind.STL,
        ArtifactKind.THREEMF,
        ArtifactKind.PNG,
    ]
    assert {o.content_type for o in BUILD_OUTPUTS} == {"model/stl", "model/3mf", "image/png"}

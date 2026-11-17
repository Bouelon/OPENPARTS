"""Conventions de nommage et de rangement des fichiers produits."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from openparts.db.models import ArtifactKind


@dataclass(frozen=True, slots=True)
class ArtifactFile:
    """Fichier produit par le build : nom dans le dossier de sortie et type MIME."""

    kind: ArtifactKind
    filename: str
    content_type: str


#: Fichiers attendus en sortie du build OpenSCAD.
BUILD_OUTPUTS: tuple[ArtifactFile, ...] = (
    ArtifactFile(ArtifactKind.STL, "piece.stl", "model/stl"),
    ArtifactFile(ArtifactKind.THREEMF, "piece.3mf", "model/3mf"),
    ArtifactFile(ArtifactKind.PNG, "thumbnail.png", "image/png"),
)

_EXTENSIONS = {
    ArtifactKind.STL: "stl",
    ArtifactKind.THREEMF: "3mf",
    ArtifactKind.PNG: "png",
    ArtifactKind.REPORT: "json",
}


def parameters_hash(values: dict[str, Any]) -> str:
    """SHA-256 du JSON canonique des valeurs de paramètres."""
    canonical = json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


def storage_key(piece_id: object, version_id: object, params_hash: str, kind: ArtifactKind) -> str:
    """Clé dans le stockage objet : ``pieces/<pièce>/<version>/<paramètres>/<fichier>``."""
    return f"pieces/{piece_id}/{version_id}/{params_hash}/piece.{_EXTENSIONS[kind]}"


def download_filename(repo: str, tag: str, kind: ArtifactKind) -> str:
    """Nom proposé au téléchargement, par exemple ``cale-de-porte-v1.0.0.stl``."""
    suffix = "-vignette" if kind is ArtifactKind.PNG else ""
    return f"{repo}-{tag}{suffix}.{_EXTENSIONS[kind]}"

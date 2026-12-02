"""Conventions de nommage et de rangement des fichiers produits."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from openparts.db.models import Artifact, ArtifactKind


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

#: Archive de la source d'une version (tar compressé, sans historique git).
SOURCE_FILE = ArtifactFile(ArtifactKind.SOURCE, "source.tar.gz", "application/gzip")
#: La source ne dépend d'aucun paramètre : empreinte conventionnelle.
SOURCE_PARAMETERS_HASH = "0" * 64

#: Taille maximale de l'image fournie par l'auteur.
IMAGE_MAX_BYTES = 5 * 1024 * 1024

_EXTENSIONS = {
    ArtifactKind.IMAGE: "image",
    ArtifactKind.STL: "stl",
    ArtifactKind.THREEMF: "3mf",
    ArtifactKind.PNG: "png",
    ArtifactKind.REPORT: "json",
    ArtifactKind.SOURCE: "tar.gz",
}


def image_content_type(head: bytes) -> str | None:
    """Type MIME d'une image PNG, JPEG ou WebP d'après ses premiers octets, sinon None."""
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    return None


def thumbnail_of(files: dict[ArtifactKind, Artifact]) -> Artifact | None:
    """Vignette d'une version : l'image de l'auteur si elle existe, sinon le rendu."""
    return files.get(ArtifactKind.IMAGE) or files.get(ArtifactKind.PNG)


def parameters_hash(values: dict[str, Any]) -> str:
    """SHA-256 du JSON canonique des valeurs de paramètres."""
    canonical = json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


def storage_key(piece_id: object, version_id: object, params_hash: str, kind: ArtifactKind) -> str:
    """Clé dans le stockage objet : ``pieces/<pièce>/<version>/<paramètres>/<fichier>``."""
    return f"pieces/{piece_id}/{version_id}/{params_hash}/piece.{_EXTENSIONS[kind]}"


def source_key(piece_id: object, version_id: object) -> str:
    """Clé de l'archive de la source : ``pieces/<pièce>/<version>/source.tar.gz``."""
    return f"pieces/{piece_id}/{version_id}/{SOURCE_FILE.filename}"


#: Extension de l'image de l'auteur selon son type.
IMAGE_EXTENSIONS = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}


def download_filename(
    repo: str,
    tag: str,
    kind: ArtifactKind,
    *,
    variant: str | None = None,
    content_type: str | None = None,
) -> str:
    """Nom proposé au téléchargement, par exemple ``cale-de-porte-v1.0.0.stl``.

    Une variante ajoute le début de l'empreinte de ses valeurs :
    ``cale-de-porte-v1.0.0-3f9a1c2e.stl``.
    """
    suffix = {
        ArtifactKind.PNG: "-vignette",
        ArtifactKind.SOURCE: "-source",
        ArtifactKind.IMAGE: "-image",
    }.get(kind, "")
    marker = f"-{variant[:8]}" if variant else ""
    extension = _EXTENSIONS[kind]
    if kind is ArtifactKind.IMAGE:
        extension = IMAGE_EXTENSIONS.get(content_type or "", "img")
    return f"{repo}-{tag}{marker}{suffix}.{extension}"

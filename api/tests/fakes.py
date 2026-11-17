"""Doublures partagées par les tests (stockage en mémoire)."""

from __future__ import annotations

import shutil
from pathlib import Path


class FakeStorage:
    """Stockage objet en mémoire, conforme au protocole ``Storage``."""

    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}

    def upload_file(self, key: str, path: Path, content_type: str) -> None:
        self.objects[key] = (path.read_bytes(), content_type)

    def download_file(self, key: str, path: Path) -> None:
        path.write_bytes(self.objects[key][0])

    def presigned_url(self, key: str, filename: str, ttl_s: int, *, inline: bool = False) -> str:
        mode = "&inline=1" if inline else ""
        return f"https://stockage.test/{key}?nom={filename}&ttl={ttl_s}{mode}"

    def put(self, key: str, source: Path, content_type: str = "application/octet-stream") -> None:
        """Dépose directement un fichier (préparation de test)."""
        self.objects[key] = (source.read_bytes(), content_type)


def copy_tree(source: Path, target: Path) -> None:
    """Copie un dossier (utilitaire de test)."""
    shutil.copytree(source, target)

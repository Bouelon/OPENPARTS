"""Archive de la source d'une version : un tar.gz reproductible de l'arbre du dépôt au tag.

L'archive est faite à l'indexation, à partir de l'arbre cloné et vérifié
(taille, nombre de fichiers, pas de lien symbolique). Elle sert deux fois :

- elle garde la source si le dépôt d'origine disparaît (téléchargeable sur la fiche) ;
- le build part d'elle, et non d'un nouveau clone : il construit exactement
  l'arbre indexé, sans accès réseau.

Elle est reproductible (ordre des fichiers, dates et propriétaires fixes) : le
même arbre donne la même empreinte.
"""

from __future__ import annotations

import gzip
import hashlib
import os
import tarfile
from pathlib import Path, PurePosixPath

#: Date fixe des entrées (1er janvier 2000) : l'archive ne dépend pas du moment du clone.
FIXED_MTIME = 946_684_800
CHUNK = 1024 * 1024


class ArchiveError(Exception):
    """Archive illisible ou non conforme. Le message, en français, est destiné à l'utilisateur."""


def make_archive(root: Path, dest: Path, prefix: str) -> None:
    """Archive ``root`` dans ``dest`` ; les entrées sont rangées sous ``prefix/``."""
    paths = sorted(_walk(root), key=lambda p: p.relative_to(root).as_posix())
    with (
        dest.open("wb") as raw,
        gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as compressed,
        tarfile.open(fileobj=compressed, mode="w", format=tarfile.PAX_FORMAT) as tar,
    ):
        tar.addfile(_entry(prefix, tarfile.DIRTYPE, 0o755))
        for path in paths:
            name = f"{prefix}/{path.relative_to(root).as_posix()}"
            if path.is_dir():
                tar.addfile(_entry(name, tarfile.DIRTYPE, 0o755))
            else:
                info = _entry(name, tarfile.REGTYPE, 0o644)
                info.size = path.stat().st_size
                with path.open("rb") as handle:
                    tar.addfile(info, handle)


def extract_archive(archive: Path, dest: Path, *, max_bytes: int, max_files: int) -> None:
    """Extrait l'archive dans ``dest`` (qui ne doit pas exister), sans le dossier de tête.

    Seuls les fichiers et dossiers ordinaires sont acceptés, dans les limites
    de taille et de nombre ; tout chemin qui sortirait de ``dest`` est refusé.
    """
    try:
        with tarfile.open(archive, mode="r:gz") as tar:
            members = _checked_members(tar, max_bytes=max_bytes, max_files=max_files)
            dest.mkdir(parents=True)
            for member, relative in members:
                target = dest.joinpath(*relative.parts) if relative.parts else dest
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                source = tar.extractfile(member)
                if source is None:  # pragma: no cover - fichier ordinaire garanti
                    raise ArchiveError(f"entrée illisible : « {member.name} »")
                with target.open("xb") as out:
                    while chunk := source.read(CHUNK):
                        out.write(chunk)
    except (tarfile.TarError, EOFError, OSError, gzip.BadGzipFile) as exc:
        raise ArchiveError(f"archive de la source illisible ({type(exc).__name__})") from exc


def _checked_members(
    tar: tarfile.TarFile, *, max_bytes: int, max_files: int
) -> list[tuple[tarfile.TarInfo, PurePosixPath]]:
    members: list[tuple[tarfile.TarInfo, PurePosixPath]] = []
    total = 0
    prefix: str | None = None
    for member in tar:
        path = PurePosixPath(member.name)
        if path.is_absolute() or ".." in path.parts or not path.parts:
            raise ArchiveError(f"chemin refusé dans l'archive : « {member.name} »")
        if not (member.isfile() or member.isdir()):
            raise ArchiveError(f"entrée non prise en charge dans l'archive : « {member.name} »")
        head = path.parts[0]
        if prefix is None:
            prefix = head
        elif head != prefix:
            raise ArchiveError("l'archive doit contenir un seul dossier de tête")
        if member.isfile():
            total += member.size
            if total > max_bytes:
                raise ArchiveError("archive de la source trop volumineuse")
        members.append((member, PurePosixPath(*path.parts[1:])))
        if len(members) > max_files + 1:
            raise ArchiveError("archive de la source : trop de fichiers")
    return members


def _walk(root: Path) -> list[Path]:
    found: list[Path] = []
    for current, dirs, files in os.walk(root, followlinks=False):
        for name in [*dirs, *files]:
            found.append(Path(current) / name)
    return found


def _entry(name: str, kind: bytes, mode: int) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.type = kind
    info.mode = mode
    info.mtime = FIXED_MTIME
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    return info


def sha256_of(path: Path) -> str:
    """Empreinte SHA-256 d'un fichier."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK):
            digest.update(chunk)
    return digest.hexdigest()

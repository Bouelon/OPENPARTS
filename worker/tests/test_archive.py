"""Archive de la source : reproductible, et extraite sans rien laisser sortir du dossier."""

from __future__ import annotations

import io
import tarfile
from pathlib import Path

import pytest

from openparts_worker.archive import ArchiveError, extract_archive, make_archive, sha256_of

LIMITS = {"max_bytes": 1_000_000, "max_files": 100}


def tree(root: Path, files: dict[str, bytes]) -> Path:
    for name, content in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(content)
    return root


def raw_archive(path: Path, members: list[tarfile.TarInfo], data: bytes = b"") -> Path:
    with tarfile.open(path, "w:gz") as tar:
        for member in members:
            tar.addfile(member, io.BytesIO(data) if member.isfile() else None)
    return path


def member(name: str, kind: bytes = tarfile.REGTYPE, size: int = 0) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.type = kind
    info.size = size
    if kind in {tarfile.SYMTYPE, tarfile.LNKTYPE}:
        info.linkname = "/etc/passwd"
    return info


def test_aller_retour(tmp_path: Path) -> None:
    files = {"piece.yaml": b"name: Cale\n", "main.scad": b"cube(1);\n", "lib/a/b.scad": b"//\n"}
    archive = tmp_path / "source.tar.gz"
    make_archive(tree(tmp_path / "src", files), archive, "cale-v1.0.0")

    with tarfile.open(archive) as tar:
        names = tar.getnames()
    assert names[0] == "cale-v1.0.0"
    assert all(n.startswith("cale-v1.0.0") for n in names)

    extract_archive(archive, tmp_path / "out", **LIMITS)
    found = {
        p.relative_to(tmp_path / "out").as_posix(): p.read_bytes()
        for p in (tmp_path / "out").rglob("*")
        if p.is_file()
    }
    assert found == files


def test_archive_reproductible(tmp_path: Path) -> None:
    files = {"b.scad": b"b", "a.scad": b"a", "dossier/c.scad": b"c"}
    first, second = tmp_path / "1.tar.gz", tmp_path / "2.tar.gz"
    make_archive(tree(tmp_path / "x", files), first, "p")
    make_archive(tree(tmp_path / "y", dict(reversed(files.items()))), second, "p")
    assert sha256_of(first) == sha256_of(second)


@pytest.mark.parametrize(
    ("members", "expected"),
    [
        ([member("p"), member("p/../../evil", size=1)], "chemin refusé"),
        ([member("/etc/cron.d/x", size=1)], "chemin refusé"),
        ([member("p"), member("p/lien", tarfile.SYMTYPE)], "non prise en charge"),
        ([member("p"), member("p/dur", tarfile.LNKTYPE)], "non prise en charge"),
        ([member("p"), member("p/fifo", tarfile.FIFOTYPE)], "non prise en charge"),
        ([member("p/a", size=1), member("q/b", size=1)], "un seul dossier de tête"),
    ],
)
def test_archive_refusee(tmp_path: Path, members: list[tarfile.TarInfo], expected: str) -> None:
    archive = raw_archive(tmp_path / "x.tar.gz", members, data=b"x")
    with pytest.raises(ArchiveError, match=expected):
        extract_archive(archive, tmp_path / "out", **LIMITS)
    assert not (tmp_path / "out").exists()


def test_archive_trop_volumineuse(tmp_path: Path) -> None:
    archive = tmp_path / "x.tar.gz"
    make_archive(tree(tmp_path / "src", {"gros.bin": b"\0" * 2000}), archive, "p")
    with pytest.raises(ArchiveError, match="trop volumineuse"):
        extract_archive(archive, tmp_path / "out", max_bytes=1000, max_files=10)


def test_archive_avec_trop_de_fichiers(tmp_path: Path) -> None:
    archive = tmp_path / "x.tar.gz"
    make_archive(tree(tmp_path / "src", {f"{i}.scad": b"" for i in range(5)}), archive, "p")
    with pytest.raises(ArchiveError, match="trop de fichiers"):
        extract_archive(archive, tmp_path / "out", max_bytes=1000, max_files=3)


def test_archive_illisible(tmp_path: Path) -> None:
    archive = tmp_path / "x.tar.gz"
    archive.write_bytes(b"\x1f\x8b pas vraiment du gzip")
    with pytest.raises(ArchiveError, match="illisible"):
        extract_archive(archive, tmp_path / "out", **LIMITS)

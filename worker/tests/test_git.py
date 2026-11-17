"""Accès git : liste des tags, clone superficiel, contrôles de l'arborescence."""

from __future__ import annotations

import socket
from collections.abc import Iterator
from pathlib import Path

import pytest

from openparts.repo_url import RepoUrl, parse_repo_url
from openparts_worker import gitfetch
from openparts_worker.git import (
    GitError,
    GitLimits,
    RemoteTag,
    check_tree,
    fetch_tag,
    list_tags,
    semver_tags,
    version_of_tag,
)
from worker.tests.gitserver import GitServer, Snapshot

LIMITS = GitLimits(timeout_s=30, max_repo_bytes=1024 * 1024)
LOCAL = "127.0.0.1"


def repo_url(url: str) -> RepoUrl:
    return parse_repo_url(url, allowed_hosts=(), insecure_hosts=("gitlocal",))


@pytest.fixture(scope="module")
def cale(git_server: GitServer) -> RepoUrl:
    url = git_server.add(
        "atelier",
        "cale",
        [
            Snapshot({"piece.yaml": b"version: 1.0.0\n"}, ["v1.0.0"], annotated=True),
            Snapshot(
                {"piece.yaml": b"version: 1.1.0\n", "src/a.scad": b"cube(1);"},
                ["1.1.0", "brouillon", "v2"],
            ),
        ],
    )
    return repo_url(url)


@pytest.mark.parametrize(
    ("tag", "version"),
    [
        ("v1.0.0", "1.0.0"),
        ("1.2.3", "1.2.3"),
        ("V2.0.0-beta.1", "2.0.0-beta.1"),
        ("v2", None),
        ("1.0", None),
        ("release-1.0.0", None),
        ("vv1.0.0", None),
    ],
)
def test_version_d_un_tag(tag: str, version: str | None) -> None:
    assert version_of_tag(tag) == version


def test_tags_de_version_tries() -> None:
    tags = [RemoteTag("v1.10.0", "c"), RemoteTag("v1.2.0", "b"), RemoteTag("x", "d")]
    assert [(t.name, v) for t, v in semver_tags(tags)] == [
        ("v1.2.0", "1.2.0"),
        ("v1.10.0", "1.10.0"),
    ]


async def test_liste_des_tags(cale: RepoUrl) -> None:
    tags = {t.name: t.commit_sha for t in await list_tags(cale, LOCAL, LIMITS)}
    assert set(tags) == {"v1.0.0", "1.1.0", "brouillon", "v2"}
    # Le tag annoté est déréférencé vers son commit.
    assert tags["v1.0.0"] != tags["1.1.0"]
    assert tags["1.1.0"] == tags["brouillon"]
    assert all(len(sha) == 40 for sha in tags.values())


async def test_clone_d_un_tag_annote(cale: RepoUrl, tmp_path: Path) -> None:
    tags = {t.name: t.commit_sha for t in await list_tags(cale, LOCAL, LIMITS)}
    dest = tmp_path / "src"
    commit = await fetch_tag(cale, LOCAL, "v1.0.0", dest, LIMITS)
    assert commit == tags["v1.0.0"]
    assert (dest / "piece.yaml").read_text() == "version: 1.0.0\n"
    assert not (dest / ".git").exists()
    assert sorted(p.name for p in dest.iterdir()) == ["piece.yaml"]


async def test_clone_d_un_tag_leger(cale: RepoUrl, tmp_path: Path) -> None:
    dest = tmp_path / "src"
    await fetch_tag(cale, LOCAL, "1.1.0", dest, LIMITS)
    assert (dest / "src" / "a.scad").read_bytes() == b"cube(1);"


async def test_tag_inexistant(cale: RepoUrl, tmp_path: Path) -> None:
    with pytest.raises(GitError, match=r"v9\.9\.9"):
        await fetch_tag(cale, LOCAL, "v9.9.9", tmp_path / "src", LIMITS)


async def test_depot_inexistant(git_server: GitServer) -> None:
    missing = repo_url(f"http://gitlocal:{git_server.port}/personne/rien")
    with pytest.raises(GitError):
        await list_tags(missing, LOCAL, LIMITS)


async def test_lien_symbolique_refuse(git_server: GitServer, tmp_path: Path) -> None:
    url = git_server.add(
        "pirate",
        "lien",
        [Snapshot({"piece.yaml": b"x"}, ["v1.0.0"], symlinks={"secret.scad": "/etc/passwd"})],
    )
    with pytest.raises(GitError, match="liens symboliques"):
        await fetch_tag(repo_url(url), LOCAL, "v1.0.0", tmp_path / "src", LIMITS)


async def test_depot_trop_gros(git_server: GitServer, tmp_path: Path) -> None:
    url = git_server.add(
        "pirate",
        "gros",
        [Snapshot({"gros.bin": b"\0" * 300_000, "b.bin": b"1" * 300_000}, ["v1.0.0"])],
    )
    small = GitLimits(timeout_s=30, max_repo_bytes=400_000)
    with pytest.raises(GitError, match=r"trop volumineux|interrompu"):
        await fetch_tag(repo_url(url), LOCAL, "v1.0.0", tmp_path / "src", small)


async def test_adresse_epinglee(cale: RepoUrl) -> None:
    # L'hôte est résolu vers l'adresse imposée : une adresse muette fait échouer l'accès.
    with pytest.raises(GitError):
        await list_tags(cale, "127.0.0.2", GitLimits(timeout_s=10, max_repo_bytes=1024))


async def test_delai_depasse(tmp_path: Path) -> None:
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()  # accepte la connexion mais ne répond jamais
    try:
        port = listener.getsockname()[1]
        silent = repo_url(f"http://gitlocal:{port}/a/b")
        with pytest.raises(GitError, match="délai dépassé"):
            await list_tags(silent, LOCAL, GitLimits(timeout_s=1, max_repo_bytes=1024))
    finally:
        listener.close()


def test_controle_de_l_arborescence(tmp_path: Path) -> None:
    (tmp_path / "a.scad").write_bytes(b"x" * 10)
    check_tree(tmp_path, 100)
    with pytest.raises(GitError, match="trop volumineux"):
        check_tree(tmp_path, 5)
    (tmp_path / "lien").symlink_to(tmp_path / "a.scad")
    with pytest.raises(GitError, match=r"« lien »"):
        check_tree(tmp_path, 100)


@pytest.fixture
def restore_getaddrinfo() -> Iterator[None]:
    original = socket.getaddrinfo
    yield
    socket.getaddrinfo = original


@pytest.mark.usefixtures("restore_getaddrinfo")
def test_epinglage_dns() -> None:
    gitfetch.pin_dns("depot.example", "127.0.0.1")
    [info, *_] = socket.getaddrinfo("depot.example", 80, type=socket.SOCK_STREAM)
    assert info[4][0] == "127.0.0.1"
    assert socket.getaddrinfo(b"DEPOT.example.", 80)[0][4][0] == "127.0.0.1"
    for other in ("autre.example", "169.254.169.254", None):
        with pytest.raises(socket.gaierror):
            socket.getaddrinfo(other, 80)

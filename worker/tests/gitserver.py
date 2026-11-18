"""Serveur git HTTP de test (dulwich) et fabrique de dépôts."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

from dulwich.objects import Blob, Commit, ObjectID, Tag, Tree
from dulwich.refs import Ref
from dulwich.repo import Repo
from dulwich.server import BackendRepo, DictBackend
from dulwich.web import HTTPGitApplication, WSGIRequestHandlerLogger, WSGIServerLogger, make_server

AUTHOR = b"Test <test@example.org>"
SYMLINK_MODE = 0o120000
FILE_MODE = 0o100644
DIR_MODE = 0o040000


@dataclass
class Snapshot:
    """Contenu d'un commit et tags qui le désignent."""

    files: dict[str, bytes]
    tags: list[str]
    annotated: bool = False
    symlinks: dict[str, str] = field(default_factory=dict)


def _tree(repo: Repo, files: dict[str, bytes], symlinks: dict[str, str]) -> ObjectID:
    nested: dict[str, object] = {}
    entries = [(name, content, FILE_MODE) for name, content in files.items()]
    entries += [(name, target.encode(), SYMLINK_MODE) for name, target in symlinks.items()]
    for name, content, mode in entries:
        node = nested
        *dirs, leaf = name.split("/")
        for part in dirs:
            node = node.setdefault(part, {})  # type: ignore[assignment]
        node[leaf] = (content, mode)

    def build(node: dict[str, object]) -> ObjectID:
        tree = Tree()
        for name, value in sorted(node.items()):
            if isinstance(value, dict):
                tree.add(name.encode(), DIR_MODE, build(value))
            else:
                content, mode = cast("tuple[bytes, int]", value)
                blob = Blob.from_string(content)
                repo.object_store.add_object(blob)
                tree.add(name.encode(), mode, blob.id)
        repo.object_store.add_object(tree)
        return tree.id

    return build(nested)


def make_repo(path: Path, snapshots: list[Snapshot]) -> Repo:
    """Dépôt nu : un commit par instantané, avec ses tags."""
    repo = Repo.init_bare(str(path), mkdir=True)
    parent: ObjectID | None = None
    for index, snap in enumerate(snapshots):
        commit = Commit()
        commit.tree = _tree(repo, snap.files, snap.symlinks)
        commit.parents = [parent] if parent else []
        commit.author = commit.committer = AUTHOR
        commit.author_time = commit.commit_time = 1_767_225_600 + index
        commit.author_timezone = commit.commit_timezone = 0
        commit.message = f"commit {index}\n".encode()
        repo.object_store.add_object(commit)
        parent = commit.id
        for name in snap.tags:
            if snap.annotated:
                tag = Tag()
                tag.tagger = AUTHOR
                tag.tag_time = 1_767_225_600
                tag.tag_timezone = 0
                tag.message = b"version\n"
                tag.name = name.encode()
                tag.object = (Commit, commit.id)
                repo.object_store.add_object(tag)
                repo.refs[Ref(f"refs/tags/{name}".encode())] = tag.id
            else:
                repo.refs[Ref(f"refs/tags/{name}".encode())] = commit.id
    if parent is not None:
        repo.refs[Ref(b"refs/heads/main")] = parent
        repo.refs.set_symbolic_ref(Ref(b"HEAD"), Ref(b"refs/heads/main"))
    return repo


class GitServer:
    """Serveur git HTTP local ; les dépôts s'ajoutent à chaud."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.repos: dict[bytes, BackendRepo] = {}
        self._replaced = 0
        self._server = make_server(
            "127.0.0.1",
            0,
            HTTPGitApplication(DictBackend(self.repos)),
            handler_class=WSGIRequestHandlerLogger,
            server_class=WSGIServerLogger,
        )
        self.port = self._server.server_port
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def add(self, owner: str, name: str, snapshots: list[Snapshot]) -> str:
        """Crée le dépôt et renvoie son URL (hôte « gitlocal », résolu en 127.0.0.1)."""
        repo = make_repo(self.root / f"{owner}-{name}.git", snapshots)
        self.repos[f"/{owner}/{name}".encode()] = repo
        return f"http://gitlocal:{self.port}/{owner}/{name}"

    def replace(self, owner: str, name: str, snapshots: list[Snapshot]) -> None:
        """Remplace un dépôt (simule un tag déplacé)."""
        self._replaced += 1
        path = self.root / f"{owner}-{name}-{self._replaced}.git"
        self.repos[f"/{owner}/{name}".encode()] = make_repo(path, snapshots)

    def remove(self, owner: str, name: str) -> None:
        """Supprime un dépôt (simule un dépôt effacé ou rendu privé)."""
        self.repos.pop(f"/{owner}/{name}".encode(), None)

    @contextmanager
    def running(self) -> Iterator[GitServer]:
        self._thread.start()
        try:
            yield self
        finally:
            self._server.shutdown()
            for repo in self.repos.values():
                if isinstance(repo, Repo):
                    repo.close()

"""Sert les pièces d'exemple comme dépôts git (développement uniquement).

Chaque sous-dossier de ``examples/`` contenant un ``piece.yaml`` devient le
dépôt ``http://<hôte>:8080/openparts/<dossier>``. Les fichiers sont committés
avec une date fixe : les SHA sont identiques à chaque démarrage. Un tag
``v<version>`` est posé, ``version`` étant lue dans le manifeste.

Un dossier ``versions/<semver>/`` dans un exemple ajoute des versions
antérieures : chacune est committée avant la version principale, avec son tag.
"""

from __future__ import annotations

import argparse
import re
import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from dulwich.objects import Blob, Commit, ObjectID, Tree
from dulwich.refs import Ref
from dulwich.repo import Repo
from dulwich.server import BackendRepo, DictBackend
from dulwich.web import (
    HTTPGitApplication,
    WSGIRequestHandlerLogger,
    WSGIServerLogger,
    make_server,
)

FIXED_TIME = 1_767_225_600  # 2026-01-01T00:00:00Z
AUTHOR = b"OpenParts <exemples@openparts.invalid>"
VERSION_RE = re.compile(r"""^version:\s*["']?([0-9A-Za-z.+-]+)["']?\s*$""", re.MULTILINE)


def manifest_version(directory: Path) -> str:
    """Version déclarée dans piece.yaml."""
    match = VERSION_RE.search((directory / "piece.yaml").read_text(encoding="utf-8"))
    if match is None:
        raise SystemExit(f"{directory}/piece.yaml : champ version introuvable")
    return match.group(1)


def files_of(directory: Path) -> Iterator[tuple[str, bytes]]:
    """Fichiers d'une version (hors dossier versions/)."""
    for path in sorted(directory.rglob("*")):
        relative = path.relative_to(directory)
        if path.is_file() and relative.parts[0] != "versions":
            yield relative.as_posix(), path.read_bytes()


def write_tree(repo: Repo, files: list[tuple[str, bytes]]) -> ObjectID:
    """Construit l'arbre git des fichiers et renvoie son identifiant."""
    nested: dict[str, Any] = {}
    for name, content in files:
        node = nested
        *dirs, leaf = name.split("/")
        for part in dirs:
            node = node.setdefault(part, {})
        node[leaf] = content

    def build(node: dict[str, Any]) -> ObjectID:
        tree = Tree()
        for name, value in sorted(node.items()):
            if isinstance(value, dict):
                tree.add(name.encode(), 0o040000, build(value))
            else:
                blob = Blob.from_string(value)
                repo.object_store.add_object(blob)
                tree.add(name.encode(), 0o100644, blob.id)
        repo.object_store.add_object(tree)
        return tree.id

    return build(nested)


def commit(repo: Repo, tree: ObjectID, parent: ObjectID | None, message: str) -> ObjectID:
    """Commit à date fixe."""
    obj = Commit()
    obj.tree = tree
    obj.parents = [parent] if parent else []
    obj.author = obj.committer = AUTHOR
    obj.author_time = obj.commit_time = FIXED_TIME
    obj.author_timezone = obj.commit_timezone = 0
    obj.encoding = b"UTF-8"
    obj.message = message.encode() + b"\n"
    repo.object_store.add_object(obj)
    return obj.id


def build_repo(source: Path, target: Path) -> Repo:
    """Dépôt nu pour un exemple, avec un tag par version."""
    repo = Repo.init_bare(str(target), mkdir=True)
    snapshots: list[tuple[str, list[tuple[str, bytes]]]] = []
    versions_dir = source / "versions"
    if versions_dir.is_dir():
        for older in sorted(versions_dir.iterdir()):
            snapshots.append((manifest_version(older), list(files_of(older))))
    snapshots.append((manifest_version(source), list(files_of(source))))

    parent: ObjectID | None = None
    for version, files in snapshots:
        parent = commit(repo, write_tree(repo, files), parent, f"Version {version}")
        repo.refs[Ref(f"refs/tags/v{version}".encode())] = parent
    assert parent is not None  # noqa: S101
    repo.refs[Ref(b"refs/heads/main")] = parent
    repo.refs.set_symbolic_ref(Ref(b"HEAD"), Ref(b"refs/heads/main"))
    print(f"dépôt openparts/{source.name} : " + ", ".join(f"v{v}" for v, _ in snapshots))
    return repo


def health_app(git_app: HTTPGitApplication) -> Any:
    """Ajoute /health devant l'application git."""

    def app(environ: dict[str, Any], start_response: Any) -> Any:
        if environ.get("PATH_INFO") == "/health":
            start_response("200 OK", [("Content-Type", "text/plain")])
            return [b"ok"]
        return git_app(environ, start_response)

    return app


def main() -> None:
    """Construit les dépôts et les sert."""
    parser = argparse.ArgumentParser()
    parser.add_argument("examples", type=Path)
    parser.add_argument("--host", default="0.0.0.0")  # noqa: S104 - service interne
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()

    workdir = Path(tempfile.mkdtemp(prefix="git-examples-"))
    repos: dict[bytes, BackendRepo] = {}
    try:
        for source in sorted(args.examples.iterdir()):
            if (source / "piece.yaml").is_file():
                repo = build_repo(source, workdir / f"{source.name}.git")
                repos[f"/openparts/{source.name}".encode()] = repo
        app = health_app(HTTPGitApplication(DictBackend(repos)))
        server = make_server(
            args.host,
            args.port,
            app,
            handler_class=WSGIRequestHandlerLogger,
            server_class=WSGIServerLogger,
        )
        print(f"écoute sur {args.host}:{args.port}")
        server.serve_forever()
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    main()

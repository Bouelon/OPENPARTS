"""Accès aux dépôts git distants : liste des tags et clone superficiel d'un tag.

Le travail réseau se fait dans un sous-processus isolé
(:mod:`openparts_worker.gitfetch`). Ce module vérifie ensuite l'arborescence
clonée : taille totale, nombre de fichiers, absence de liens symboliques.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import semver

from openparts.repo_url import RepoUrl

MAX_FILES = 5000
MAX_STDOUT = 1024 * 1024
#: Variables d'environnement transmises au sous-processus (pas de proxy, pas de secrets).
_SAFE_ENV = ("PATH", "LANG", "LC_ALL", "PYTHONPATH", "VIRTUAL_ENV", "SSL_CERT_FILE")


class GitError(Exception):
    """Échec d'une opération git. Le message, en français, est destiné à l'utilisateur."""


@dataclass(frozen=True, slots=True)
class RemoteTag:
    """Tag distant et commit pointé."""

    name: str
    commit_sha: str


@dataclass(frozen=True, slots=True)
class GitLimits:
    """Bornes d'une opération git."""

    timeout_s: float
    max_repo_bytes: int


def version_of_tag(tag: str) -> str | None:
    """Version semver d'un tag (``v1.2.0`` ou ``1.2.0``), ``None`` si ce n'en est pas un."""
    candidate = tag[1:] if tag[:1] in {"v", "V"} else tag
    return candidate if semver.Version.is_valid(candidate) else None


def semver_tags(tags: list[RemoteTag]) -> list[tuple[RemoteTag, str]]:
    """Tags de version, triés de la plus ancienne à la plus récente."""
    found = [(t, v) for t in tags if (v := version_of_tag(t.name)) is not None]
    return sorted(found, key=lambda item: semver.Version.parse(item[1]))


async def list_tags(repo: RepoUrl, address: str, limits: GitLimits) -> list[RemoteTag]:
    """Tags du dépôt distant."""
    payload = await _run("ls-remote", repo, address, limits)
    return [RemoteTag(name=t["name"], commit_sha=t["sha"]) for t in payload["tags"]]


async def fetch_tag(repo: RepoUrl, address: str, tag: str, dest: Path, limits: GitLimits) -> str:
    """Clone le tag dans ``dest`` (qui ne doit pas exister) et renvoie le SHA du commit.

    Le dossier ``.git`` est supprimé : seul l'arbre de travail est conservé.
    """
    payload = await _run("clone", repo, address, limits, tag=tag, dest=dest)
    shutil.rmtree(dest / ".git", ignore_errors=True)
    check_tree(dest, limits.max_repo_bytes)
    return str(payload["commit"])


def check_tree(root: Path, max_bytes: int) -> None:
    """Refuse les arborescences trop grosses ou contenant des liens symboliques."""
    total = 0
    count = 0
    for current, dirs, files in os.walk(root, followlinks=False):
        for name in [*dirs, *files]:
            path = Path(current) / name
            if path.is_symlink():
                relative = path.relative_to(root)
                raise GitError(f"liens symboliques non pris en charge : « {relative} »")
        for name in files:
            count += 1
            total += (Path(current) / name).lstat().st_size
        if count > MAX_FILES:
            raise GitError(f"dépôt trop volumineux : plus de {MAX_FILES} fichiers")
        if total > max_bytes:
            raise GitError(f"dépôt trop volumineux : plus de {max_bytes // (1024 * 1024)} Mo")


async def _run(
    action: str,
    repo: RepoUrl,
    address: str,
    limits: GitLimits,
    *,
    tag: str | None = None,
    dest: Path | None = None,
) -> dict[str, Any]:
    args = [
        sys.executable,
        "-m",
        "openparts_worker.gitfetch",
        action,
        "--url",
        repo.url,
        "--host",
        repo.host,
        "--address",
        address,
        "--max-file-bytes",
        str(limits.max_repo_bytes),
        "--max-cpu-s",
        str(int(limits.timeout_s) + 5),
    ]
    if tag is not None and dest is not None:
        args += ["--tag", tag, "--dest", str(dest)]
    env = {k: os.environ[k] for k in _SAFE_ENV if k in os.environ}
    home = (dest.parent if dest is not None else Path("/tmp")) / ".gitfetch-home"  # noqa: S108
    home.mkdir(parents=True, exist_ok=True)
    env |= {"HOME": str(home), "GIT_CONFIG_NOSYSTEM": "1", "PYTHONDONTWRITEBYTECODE": "1"}

    process = await asyncio.create_subprocess_exec(
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=env,
        start_new_session=True,
    )
    try:
        async with asyncio.timeout(limits.timeout_s):
            stdout, _stderr = await process.communicate()
    except TimeoutError:
        process.kill()
        await process.wait()
        raise GitError(f"délai dépassé ({limits.timeout_s:g} s) pour accéder au dépôt") from None
    finally:
        shutil.rmtree(home, ignore_errors=True)

    lines = stdout[-MAX_STDOUT:].decode("utf-8", "replace").strip().splitlines()
    try:
        payload: dict[str, Any] = json.loads(lines[-1]) if lines else {}
    except json.JSONDecodeError:
        payload = {}
    if process.returncode != 0 or "error" in payload or not payload:
        raise GitError(_explain(action, payload, process.returncode, tag))
    return payload


def _explain(action: str, payload: dict[str, Any], code: int | None, tag: str | None) -> str:
    error = str(payload.get("error", ""))
    detail = str(payload.get("detail", ""))
    if code is not None and code < 0:
        return "accès au dépôt interrompu (limite de taille, de mémoire ou de temps atteinte)"
    if error == "NotGitRepository" or "not found" in detail.lower() or "404" in detail:
        return "dépôt introuvable ou privé"
    if error in {"HangupException", "GitProtocolError", "ConnectionError", "gaierror"}:
        return "le serveur git n'a pas répondu correctement"
    if action == "clone" and tag is not None:
        return f"impossible de récupérer le tag « {tag} » ({error or 'erreur inconnue'})"
    return f"impossible de lire le dépôt ({error or 'erreur inconnue'})"

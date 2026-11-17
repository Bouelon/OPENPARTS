"""Indexation d'une pièce : une version par tag git.

Pour chaque tag de version (``v1.2.0`` ou ``1.2.0``) pas encore connu :

1. clone superficiel du tag ;
2. lecture et validation de ``piece.yaml`` ;
3. contrôle de cohérence : la version du manifeste doit être celle du tag,
   et le point d'entrée doit exister ;
4. création de la :class:`Version`, puis d'un job de build.

Les versions sont immuables : un tag déjà indexé n'est pas relu, même s'il a
été déplacé (ce cas est signalé dans le journal).
"""

from __future__ import annotations

import datetime as dt
import shutil
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any

import semver
from sqlalchemy import select

from openparts.db.models import BuildJob, JobKind, Piece, Version
from openparts.manifest import MANIFEST_FILENAME, Manifest, ManifestError, load_manifest_file
from openparts.repo_url import RepoUrl, RepoUrlError, parse_repo_url, resolve_repo_host
from openparts.services.jobs import create_job, dispatch
from openparts_worker.git import GitError, GitLimits, RemoteTag, fetch_tag, list_tags, semver_tags
from openparts_worker.jobs import JobError, JobLog

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from openparts.config import Settings
    from openparts.repo_url import Resolver
    from openparts_worker.context import WorkerContext


def git_limits(settings: Settings) -> GitLimits:
    """Bornes des opérations git selon la configuration."""
    return GitLimits(
        timeout_s=settings.git_timeout_s, max_repo_bytes=settings.repo_max_size_mb * 1024 * 1024
    )


def repo_of(piece: Piece, settings: Settings) -> RepoUrl:
    """URL du dépôt revalidée avec la configuration actuelle."""
    try:
        return parse_repo_url(
            piece.repo_url,
            allowed_hosts=settings.allowed_git_hosts,
            insecure_hosts=settings.insecure_git_hosts,
        )
    except RepoUrlError as exc:
        raise JobError(f"URL du dépôt refusée : {exc}") from exc


async def resolve(repo: RepoUrl, resolver: Resolver | None) -> str:
    """Adresse IP vérifiée de l'hôte du dépôt."""
    try:
        if resolver is None:
            return await resolve_repo_host(repo)
        return await resolve_repo_host(repo, resolver)
    except RepoUrlError as exc:
        raise JobError(str(exc)) from exc


def read_manifest(root: Path, tag: str, version: str) -> Manifest:
    """Lit et vérifie le manifeste d'un tag cloné. Lève ManifestError ou ValueError."""
    path = root / MANIFEST_FILENAME
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"fichier {MANIFEST_FILENAME} absent à la racine du dépôt")
    manifest = load_manifest_file(path)
    if manifest.version != version:
        raise ValueError(
            f"la version du manifeste ({manifest.version}) ne correspond pas au tag « {tag} » "
            f"(attendu : {version})"
        )
    entry = root / manifest.entrypoint
    if not entry.is_file() or entry.is_symlink():
        raise ValueError(f"point d'entrée introuvable : « {manifest.entrypoint} »")
    return manifest


async def index_piece(
    session: AsyncSession,
    job: BuildJob,
    log: JobLog,
    context: WorkerContext,
    *,
    resolver: Resolver | None = None,
) -> dict[str, Any]:
    """Corps du job d'indexation. Renvoie le résultat structuré."""
    settings = context.settings
    piece = await session.get_one(Piece, job.piece_id)
    repo = repo_of(piece, settings)
    log.add(f"dépôt : {repo.url}")
    address = await resolve(repo, resolver)
    limits = git_limits(settings)

    try:
        remote_tags = await list_tags(repo, address, limits)
    except GitError as exc:
        raise JobError(str(exc)) from exc
    versions = semver_tags(remote_tags)
    ignored = sorted({t.name for t in remote_tags} - {t.name for t, _ in versions})
    log.add(f"{len(remote_tags)} tag(s), dont {len(versions)} de version")
    if ignored:
        log.add(f"tags ignorés (pas au format semver) : {', '.join(ignored[:20])}")
    if not versions:
        raise JobError(
            "aucun tag de version : publiez un tag au format v1.0.0 (ou 1.0.0) "
            "qui correspond au champ « version » du manifeste",
            result={"tags": len(remote_tags), "created": [], "errors": []},
        )

    known = {
        v.tag: v for v in await session.scalars(select(Version).where(Version.piece_id == piece.id))
    }
    candidates = [(t, v) for t, v in versions if t.name not in known]
    for tag, _ in versions:
        existing = known.get(tag.name)
        if existing is not None and existing.commit_sha != tag.commit_sha:
            log.add(f"tag « {tag.name} » déplacé depuis son indexation : version conservée")
    skipped = candidates[: max(0, len(candidates) - settings.max_tags_per_index)]
    candidates = candidates[len(skipped) :]
    if skipped:
        log.add(f"{len(skipped)} ancien(s) tag(s) non indexé(s) (limite par indexation)")

    workdir = settings.builds_dir / f"index-{job.id}"
    created: list[Version] = []
    errors: list[dict[str, Any]] = []
    try:
        for index, (tag, version) in enumerate(candidates):
            outcome = await _index_tag(
                session,
                piece=piece,
                repo=repo,
                address=address,
                tag=tag,
                version=version,
                dest=workdir / str(index),
                limits=limits,
                log=log,
            )
            if isinstance(outcome, Version):
                created.append(outcome)
            else:
                errors.append(outcome)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    all_versions = [*known.values(), *created]
    result: dict[str, Any] = {
        "tags": len(remote_tags),
        "created": [v.tag for v in created],
        "unchanged": sorted(known),
        "errors": errors,
    }
    if not all_versions:
        first = errors[0] if errors else {"tag": "?", "message": "aucune version valide"}
        raise JobError(
            f"aucune version valide ; tag « {first['tag']} » : {first['message']}", result
        )

    _update_piece(piece, all_versions)
    builds: list[BuildJob] = [
        await create_job(session, JobKind.BUILD, piece, version) for version in created
    ]
    await session.commit()
    for build in builds:
        await dispatch(session, context.broker, build)
        log.add(f"build mis en file pour {build.version_id} (job {build.id})")
    result["builds"] = [str(b.id) for b in builds]
    return result


async def _index_tag(
    session: AsyncSession,
    *,
    piece: Piece,
    repo: RepoUrl,
    address: str,
    tag: RemoteTag,
    version: str,
    dest: Path,
    limits: GitLimits,
    log: JobLog,
) -> Version | dict[str, Any]:
    log.add(f"tag « {tag.name} » : récupération")
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        commit = await fetch_tag(repo, address, tag.name, dest, limits)
        manifest = read_manifest(dest, tag.name, version)
    except ManifestError as exc:
        log.block(f"tag « {tag.name} » : manifeste invalide", str(exc))
        return {
            "tag": tag.name,
            "message": "manifeste invalide",
            "issues": [issue.to_dict() for issue in exc.issues],
        }
    except (GitError, ValueError) as exc:
        log.add(f"tag « {tag.name} » : {exc}")
        return {"tag": tag.name, "message": str(exc)}
    finally:
        shutil.rmtree(dest, ignore_errors=True)

    record = Version(
        id=uuid.uuid4(),
        piece=piece,
        tag=tag.name,
        semver=version,
        commit_sha=commit,
        manifest=manifest.model_dump(mode="json"),
    )
    session.add(record)
    await session.flush()
    log.add(f"tag « {tag.name} » : version {version} créée ({commit[:12]})")
    return record


def _update_piece(piece: Piece, versions: list[Version]) -> None:
    """Recopie sur la pièce les métadonnées de la version la plus récente."""
    latest = max(versions, key=lambda v: semver.Version.parse(v.semver))
    manifest = Manifest.model_validate(latest.manifest)
    piece.name = manifest.name
    piece.description = manifest.description
    piece.license = manifest.license
    piece.tags = list(manifest.tags)
    piece.forked_from_url = manifest.forked_from
    piece.indexed_at = dt.datetime.now(dt.UTC)

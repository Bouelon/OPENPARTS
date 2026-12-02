"""Indexation d'une pièce : une version par tag git, et sa source archivée.

À chaque passage (ajout, webhook ou vérification périodique) :

1. liste des tags du dépôt ; le contact (réussi ou non) est enregistré sur la
   pièce : après plusieurs échecs de suite, la fiche indique que le dépôt
   d'origine est introuvable, et la pièce reste publiée grâce à ses archives ;
2. état des versions connues : tag toujours présent, déplacé vers un autre
   commit ou supprimé (la version publiée ne change jamais) ;
3. pour chaque nouveau tag de version (``v1.2.0`` ou ``1.2.0``) : clone
   superficiel, lecture et validation de ``piece.yaml`` (la version du
   manifeste doit être celle du tag, le point d'entrée doit exister), archive
   de la source dans le stockage objet, création de la :class:`Version` et
   d'un job de build ;
4. les versions indexées avant l'archivage des sources sont archivées à leur
   tour, si leur tag désigne toujours le même commit.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import os
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import semver
from sqlalchemy import select

from openparts.db.models import (
    Artifact,
    ArtifactKind,
    BuildJob,
    JobKind,
    Piece,
    UpstreamState,
    Version,
)
from openparts.manifest import MANIFEST_FILENAME, Manifest, ManifestError, load_manifest_file
from openparts.repo_url import RepoUrl, RepoUrlError, parse_configured_url, resolve_repo_host
from openparts.services.accounts import verify_tag, verify_tag_claims
from openparts.services.artifacts import SOURCE_FILE, SOURCE_PARAMETERS_HASH, source_key
from openparts.services.jobs import create_job, dispatch
from openparts.services.pieces import link_forks, normalized_fork_url
from openparts_worker.archive import make_archive, sha256_of
from openparts_worker.git import GitError, GitLimits, RemoteTag, fetch_tag, list_tags, semver_tags
from openparts_worker.jobs import JobError, JobLog

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from openparts.config import Settings
    from openparts.repo_url import Resolver
    from openparts.storage import Storage
    from openparts_worker.context import WorkerContext


def git_limits(settings: Settings) -> GitLimits:
    """Bornes des opérations git selon la configuration."""
    return GitLimits(
        timeout_s=settings.git_timeout_s, max_repo_bytes=settings.repo_max_size_mb * 1024 * 1024
    )


def repo_of(piece: Piece, settings: Settings) -> RepoUrl:
    """URL du dépôt revalidée avec la configuration actuelle."""
    try:
        return parse_configured_url(piece.repo_url, settings)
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
    if manifest.image is not None:
        image = root / manifest.image
        if not image.is_file() or image.is_symlink():
            raise ValueError(f"image introuvable : « {manifest.image} »")
    return manifest


def record_contact(piece: Piece, now: dt.datetime) -> None:
    """Le dépôt a répondu : la série d'échecs est remise à zéro."""
    piece.checked_at = now
    piece.check_failures = 0
    piece.unreachable_since = None


def record_failure(piece: Piece, now: dt.datetime) -> None:
    """Le dépôt n'a pas répondu (supprimé, privé, hôte disparu ou en panne)."""
    piece.check_failures += 1
    if piece.unreachable_since is None:
        piece.unreachable_since = now


def update_upstream(
    versions: list[Version], remote: dict[str, RemoteTag], now: dt.datetime, log: JobLog
) -> None:
    """État du tag de chaque version connue dans le dépôt d'origine."""
    for version in versions:
        tag = remote.get(version.tag)
        if tag is None:
            state = UpstreamState.REMOVED
        elif tag.commit_sha == version.commit_sha:
            state = UpstreamState.PRESENT
        else:
            state = UpstreamState.MOVED
        if state is UpstreamState.MOVED:
            log.add(f"tag « {version.tag} » déplacé depuis son indexation : version conservée")
        elif state is UpstreamState.REMOVED:
            log.add(f"tag « {version.tag} » supprimé du dépôt : version et source conservées")
        if state is not version.upstream:
            version.upstream = state
            version.upstream_changed_at = now


@dataclass(frozen=True, slots=True)
class _Fetch:
    """Paramètres communs aux clones d'une indexation."""

    session: AsyncSession
    storage: Storage
    job: BuildJob
    piece: Piece
    repo: RepoUrl
    address: str
    limits: GitLimits
    log: JobLog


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
    limits = git_limits(settings)
    address, remote_tags = await _contact(
        session, piece, repo=repo, limits=limits, log=log, resolver=resolver
    )

    known_list = list(await session.scalars(select(Version).where(Version.piece_id == piece.id)))
    now = dt.datetime.now(dt.UTC)
    update_upstream(known_list, {t.name: t for t in remote_tags}, now, log)
    for claim in await verify_tag_claims(session, piece, [t.name for t in remote_tags], now):
        log.add(f"tag « {verify_tag(claim.code or '')} » trouvé : gestion de la pièce confirmée")
    await session.commit()

    versions = semver_tags(remote_tags)
    ignored = sorted({t.name for t in remote_tags} - {t.name for t, _ in versions})
    log.add(f"{len(remote_tags)} tag(s), dont {len(versions)} de version")
    if ignored:
        log.add(f"tags ignorés (pas au format semver) : {', '.join(ignored[:20])}")
    if not versions and not known_list:
        raise JobError(
            "aucun tag de version : publiez un tag au format v1.0.0 (ou 1.0.0) "
            "qui correspond au champ « version » du manifeste",
            result={"tags": len(remote_tags), "created": [], "errors": []},
        )

    known = {v.tag: v for v in known_list}
    candidates = [(t, v) for t, v in versions if t.name not in known]
    skipped = candidates[: max(0, len(candidates) - settings.max_tags_per_index)]
    candidates = candidates[len(skipped) :]
    if skipped:
        log.add(f"{len(skipped)} ancien(s) tag(s) non indexé(s) (limite par indexation)")
    backfill = await _without_source(session, known_list)
    backfill = backfill[: max(0, settings.max_tags_per_index - len(candidates))]

    fetch = _Fetch(session, context.storage, job, piece, repo, address, limits, log)
    created, errors, archived = await _fetch_all(
        fetch, candidates, backfill, settings.builds_dir / f"index-{job.id}"
    )

    all_versions = [*known_list, *created]
    result: dict[str, Any] = {
        "tags": len(remote_tags),
        "created": [v.tag for v in created],
        "unchanged": sorted(known),
        "archived": archived,
        "errors": errors,
    }
    if not all_versions:
        first = errors[0] if errors else {"tag": "?", "message": "aucune version valide"}
        raise JobError(
            f"aucune version valide ; tag « {first['tag']} » : {first['message']}", result
        )

    _update_piece(piece, all_versions)
    piece.forked_from_url = normalized_fork_url(piece.forked_from_url, settings)
    await link_forks(session, piece)
    builds: list[BuildJob] = [
        await create_job(session, JobKind.BUILD, piece, version) for version in created
    ]
    await session.commit()
    for build in builds:
        await dispatch(session, context.broker, build)
        log.add(f"build mis en file pour {build.version_id} (job {build.id})")
    result["builds"] = [str(b.id) for b in builds]
    return result


async def _fetch_all(
    fetch: _Fetch,
    candidates: list[tuple[RemoteTag, str]],
    backfill: list[Version],
    workdir: Path,
) -> tuple[list[Version], list[dict[str, Any]], list[str]]:
    """Nouveaux tags indexés, erreurs par tag, et anciennes versions archivées."""
    created: list[Version] = []
    errors: list[dict[str, Any]] = []
    archived: list[str] = []
    try:
        for index, (tag, version) in enumerate(candidates):
            outcome = await _index_tag(fetch, tag, version, workdir / str(index))
            if isinstance(outcome, Version):
                created.append(outcome)
            else:
                errors.append(outcome)
        for index, existing in enumerate(backfill):
            if await _archive_existing(fetch, existing, workdir / f"ancien-{index}"):
                archived.append(existing.tag)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    return created, errors, archived


async def _contact(
    session: AsyncSession,
    piece: Piece,
    *,
    repo: RepoUrl,
    limits: GitLimits,
    log: JobLog,
    resolver: Resolver | None,
) -> tuple[str, list[RemoteTag]]:
    """Adresse vérifiée et tags du dépôt ; le contact, réussi ou non, est enregistré."""
    now = dt.datetime.now(dt.UTC)
    try:
        address = await resolve(repo, resolver)
        remote_tags = await list_tags(repo, address, limits)
    except (JobError, GitError) as exc:
        record_failure(piece, now)
        await session.commit()
        log.add(f"dépôt injoignable ({piece.check_failures} échec(s) de suite)")
        raise JobError(str(exc), {"reachable": False}) from exc
    record_contact(piece, now)
    return address, remote_tags


async def _without_source(session: AsyncSession, versions: list[Version]) -> list[Version]:
    """Versions dont le tag est intact mais dont la source n'est pas encore archivée."""
    present = [v for v in versions if v.upstream is UpstreamState.PRESENT]
    if not present:
        return []
    archived = set(
        await session.scalars(
            select(Artifact.version_id).where(
                Artifact.version_id.in_([v.id for v in present]),
                Artifact.kind == ArtifactKind.SOURCE,
            )
        )
    )
    return sorted(
        (v for v in present if v.id not in archived),
        key=lambda v: semver.Version.parse(v.semver),
        reverse=True,
    )


async def _index_tag(
    fetch: _Fetch, tag: RemoteTag, version: str, dest: Path
) -> Version | dict[str, Any]:
    log = fetch.log
    log.add(f"tag « {tag.name} » : récupération")
    dest.parent.mkdir(parents=True, exist_ok=True)
    archive = dest.with_name(f"{dest.name}.tar.gz")
    try:
        commit = await fetch_tag(fetch.repo, fetch.address, tag.name, dest, fetch.limits)
        manifest = read_manifest(dest, tag.name, version)
        await asyncio.to_thread(make_archive, dest, archive, _prefix(fetch.repo, tag.name))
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

    try:
        record = Version(
            id=uuid.uuid4(),
            piece=fetch.piece,
            tag=tag.name,
            semver=version,
            commit_sha=commit,
            manifest=manifest.model_dump(mode="json"),
            upstream=UpstreamState.PRESENT,
        )
        fetch.session.add(record)
        await fetch.session.flush()
        await _store_source(fetch, record, archive)
    finally:
        archive.unlink(missing_ok=True)
    log.add(f"tag « {tag.name} » : version {version} créée ({commit[:12]}), source archivée")
    return record


async def _archive_existing(fetch: _Fetch, version: Version, dest: Path) -> bool:
    """Archive la source d'une version indexée avant l'archivage des sources."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    archive = dest.with_name(f"{dest.name}.tar.gz")
    try:
        commit = await fetch_tag(fetch.repo, fetch.address, version.tag, dest, fetch.limits)
        if commit != version.commit_sha:
            fetch.log.add(f"tag « {version.tag} » : commit différent, source non archivée")
            return False
        await asyncio.to_thread(make_archive, dest, archive, _prefix(fetch.repo, version.tag))
        await _store_source(fetch, version, archive)
    except GitError as exc:
        fetch.log.add(f"tag « {version.tag} » : archivage de la source impossible ({exc})")
        return False
    finally:
        shutil.rmtree(dest, ignore_errors=True)
        archive.unlink(missing_ok=True)
    fetch.log.add(f"tag « {version.tag} » : source archivée")
    return True


async def _store_source(fetch: _Fetch, version: Version, archive: Path) -> None:
    key = source_key(fetch.piece.id, version.id)
    digest = await asyncio.to_thread(sha256_of, archive)
    size = await asyncio.to_thread(os.path.getsize, archive)
    await asyncio.to_thread(fetch.storage.upload_file, key, archive, SOURCE_FILE.content_type)
    fetch.session.add(
        Artifact(
            version_id=version.id,
            build_job_id=fetch.job.id,
            kind=ArtifactKind.SOURCE,
            parameters_hash=SOURCE_PARAMETERS_HASH,
            storage_key=key,
            size_bytes=size,
            sha256=digest,
            content_type=SOURCE_FILE.content_type,
            meta={"commit": version.commit_sha},
        )
    )
    await fetch.session.flush()


def _prefix(repo: RepoUrl, tag: str) -> str:
    """Dossier de tête de l'archive, par exemple ``cale-de-porte-v1.0.0``."""
    return f"{repo.repo}-{tag}".replace("/", "-")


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

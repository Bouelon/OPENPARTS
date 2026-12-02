"""Catalogue : lecture des pièces, de leurs versions et de leur état.

Les données sont assemblées par lots (quelques requêtes par page, pas une par
pièce). Les mêmes « documents » servent à la liste paginée et à l'index de
recherche, pour que les deux présentent exactement la même chose.
"""

from __future__ import annotations

import logging
import math
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

import semver
from sqlalchemy import ColumnElement, func, select

from openparts.db.models import Artifact, ArtifactKind, BuildJob, JobKind, JobStatus, Piece, Version
from openparts.manifest import Manifest, analyze_license
from openparts.services.artifacts import parameters_hash, thumbnail_of

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from openparts.search import SearchIndex

logger = logging.getLogger(__name__)

ListSort = Literal["recent", "name"]
SourceStatus = Literal["available", "unreachable", "missing"]


def source_status(piece: Piece, missing_after: int) -> SourceStatus:
    """État du dépôt d'origine : joignable, injoignable depuis peu, ou introuvable.

    « missing » après ``missing_after`` échecs de suite : la pièce reste publiée,
    avec la source archivée de chaque version.
    """
    if piece.check_failures == 0:
        return "available"
    return "missing" if piece.check_failures >= missing_after else "unreachable"


def published() -> ColumnElement[bool]:
    """Condition SQL des pièces publiées : au moins une version, et non retirées."""
    return Piece.name.is_not(None) & Piece.hidden_at.is_(None)


#: Nombre maximal de dérivées listées sur une fiche.
MAX_FORKS = 50


async def published_piece(session: AsyncSession, piece_id: uuid.UUID | None) -> Piece | None:
    """La pièce, si elle est publiée."""
    if piece_id is None:
        return None
    return await session.scalar(select(Piece).where(Piece.id == piece_id, published()))


async def forks_of(session: AsyncSession, piece_id: uuid.UUID) -> list[Piece]:
    """Dérivées publiées de la pièce, les plus récemment indexées d'abord."""
    return list(
        await session.scalars(
            select(Piece)
            .where(Piece.forked_from_id == piece_id, published())
            .order_by(Piece.indexed_at.desc().nulls_last(), Piece.id)
            .limit(MAX_FORKS)
        )
    )


@dataclass
class VersionState:
    """Une version et l'état de ses jobs et fichiers (paramètres par défaut)."""

    version: Version
    manifest: Manifest
    piece_repo: str = ""
    """Nom du dépôt, pour nommer les fichiers téléchargés."""
    build: BuildJob | None = None
    validation: BuildJob | None = None
    files: dict[ArtifactKind, Artifact] = field(default_factory=dict)

    @property
    def validated(self) -> bool | None:
        """Verdict de la dernière validation terminée ; None si aucune."""
        job = self.validation
        if job is None or job.status is not JobStatus.SUCCEEDED or job.result is None:
            return None
        return bool(job.result.get("passed"))

    @property
    def validation_result(self) -> dict[str, Any]:
        """Résultat de la dernière validation réussie (vide sinon)."""
        job = self.validation
        if job is None or job.status is not JobStatus.SUCCEEDED or job.result is None:
            return {}
        return job.result


def semver_key(version: Version) -> semver.Version:
    """Clé de tri des versions."""
    return semver.Version.parse(version.semver)


async def version_states(
    session: AsyncSession, versions: Sequence[Version]
) -> dict[uuid.UUID, VersionState]:
    """État de chaque version : dernier build, dernière validation, fichiers."""
    states = {
        v.id: VersionState(version=v, manifest=Manifest.model_validate(v.manifest))
        for v in versions
    }
    if not states:
        return states
    ids = list(states)
    rows = await session.execute(
        select(Piece.id, Piece.repo).where(Piece.id.in_({v.piece_id for v in versions}))
    )
    repos: dict[uuid.UUID, str] = {row[0]: row[1] for row in rows.all()}
    for state in states.values():
        state.piece_repo = repos.get(state.version.piece_id, "")
    jobs = await session.scalars(
        select(BuildJob)
        .where(
            BuildJob.version_id.in_(ids),
            BuildJob.kind.in_([JobKind.BUILD, JobKind.VALIDATE]),
            BuildJob.parameters_hash.is_(None),  # build de référence, pas les variantes
        )
        .order_by(BuildJob.created_at, BuildJob.id)
    )
    for job in jobs:  # du plus ancien au plus récent : le dernier l'emporte
        state = states[job.version_id]  # type: ignore[index]
        if job.kind is JobKind.BUILD:
            state.build = job
        else:
            state.validation = job

    artifacts = await session.scalars(select(Artifact).where(Artifact.version_id.in_(ids)))
    for artifact in artifacts:
        state = states[artifact.version_id]
        if artifact.kind is ArtifactKind.SOURCE or artifact.parameters_hash == parameters_hash(
            state.manifest.default_parameters()
        ):
            state.files[artifact.kind] = artifact
    return states


async def versions_of(
    session: AsyncSession, piece_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[Version]]:
    """Versions de chaque pièce, de la plus récente à la plus ancienne."""
    grouped: dict[uuid.UUID, list[Version]] = {pid: [] for pid in piece_ids}
    if not piece_ids:
        return grouped
    for version in await session.scalars(select(Version).where(Version.piece_id.in_(piece_ids))):
        grouped[version.piece_id].append(version)
    for versions in grouped.values():
        versions.sort(key=semver_key, reverse=True)
    return grouped


def piece_document(piece: Piece, latest: VersionState, versions_count: int) -> dict[str, Any]:
    """Document de catalogue (liste et index de recherche) d'une pièce."""
    manifest = latest.manifest
    license_info = analyze_license(manifest.license)
    result = latest.validation_result
    slicing = result.get("slicing") or {}
    mesh = result.get("mesh") or {}
    thumbnail = thumbnail_of(latest.files)
    indexed_at = piece.indexed_at or piece.created_at
    return {
        "id": str(piece.id),
        "slug": piece.slug,
        "name": manifest.name,
        "name_sort": manifest.name.casefold(),
        "description": manifest.description,
        "translations": {code: tr.model_dump() for code, tr in manifest.translations.items()},
        "license": manifest.license,
        "licenses": list(license_info.licenses),
        "license_free": license_info.is_free,
        "tags": list(manifest.tags),
        "materials": [m.value for m in manifest.material],
        "authors": [a.name for a in manifest.authors],
        "latest_version": latest.version.tag,
        "latest_semver": latest.version.semver,
        "versions_count": versions_count,
        "validated": latest.validated,
        "print_time_s": slicing.get("print_time_s") if slicing.get("ok") else None,
        "filament_g": slicing.get("filament_g") if slicing.get("ok") else None,
        "size_mm": mesh.get("size_mm"),
        "thumbnail_id": str(thumbnail.id) if thumbnail else None,
        "indexed_at": int(indexed_at.timestamp()),
    }


async def piece_documents(
    session: AsyncSession, pieces: Sequence[Piece]
) -> dict[uuid.UUID, dict[str, Any]]:
    """Documents des pièces publiées : au moins une version, non retirées (dans l'ordre donné)."""
    pieces = [p for p in pieces if p.hidden_at is None]
    grouped = await versions_of(session, [p.id for p in pieces])
    latest = [versions[0] for versions in grouped.values() if versions]
    states = await version_states(session, latest)
    documents: dict[uuid.UUID, dict[str, Any]] = {}
    for piece in pieces:
        versions = grouped[piece.id]
        if versions:
            documents[piece.id] = piece_document(piece, states[versions[0].id], len(versions))
    return documents


async def list_pieces(
    session: AsyncSession, *, page: int, per_page: int, sort: ListSort
) -> tuple[list[dict[str, Any]], int]:
    """Page de pièces publiées (au moins une version, non retirées) et nombre total."""
    condition = published()
    total = await session.scalar(select(func.count()).select_from(Piece).where(condition)) or 0
    order = (
        (Piece.indexed_at.desc().nulls_last(), Piece.id)
        if sort == "recent"
        else (func.lower(Piece.name), Piece.id)
    )
    pieces = list(
        await session.scalars(
            select(Piece)
            .where(condition)
            .order_by(*order)
            .offset((page - 1) * per_page)
            .limit(per_page)
        )
    )
    documents = await piece_documents(session, pieces)
    return [documents[p.id] for p in pieces if p.id in documents], total


#: Score minimal (cosinus) pour proposer une pièce comme semblable.
MIN_SIMILARITY = 0.6


async def similar_pieces(
    session: AsyncSession, piece: Piece, limit: int
) -> list[tuple[dict[str, Any], float]]:
    """Pièces publiées les plus proches de ``piece`` par l'aspect de leur vignette.

    On compare les vecteurs de la dernière version qui en a un, calculés par le
    même modèle. Renvoie les documents de catalogue et leur score, du plus proche
    au moins proche, au plus ``limit``.
    """
    rows = await session.execute(
        select(Version.piece_id, Version.semver, Version.embedding, Version.embedding_model)
        .join(Piece, Piece.id == Version.piece_id)
        .where(published(), Version.embedding.is_not(None))
    )
    latest: dict[uuid.UUID, tuple[semver.Version, list[float], str]] = {}
    for piece_id, version, vector, model in rows.all():
        key = semver.Version.parse(version)
        if vector is None or model is None:
            continue
        if piece_id not in latest or key > latest[piece_id][0]:
            latest[piece_id] = (key, vector, model)
    if piece.id not in latest:
        return []
    _, target, model = latest.pop(piece.id)
    scores = sorted(
        (
            (math.sumprod(target, vector), piece_id)
            for piece_id, (_, vector, other) in latest.items()
            if other == model
        ),
        reverse=True,
    )
    best = [(piece_id, score) for score, piece_id in scores[:limit] if score >= MIN_SIMILARITY]
    if not best:
        return []
    pieces = await session.scalars(select(Piece).where(Piece.id.in_([p for p, _ in best])))
    documents = await piece_documents(session, list(pieces))
    return [(documents[p], s) for p, s in best if p in documents]


async def sync_search(
    session: AsyncSession, search: SearchIndex, piece_ids: Sequence[uuid.UUID]
) -> None:
    """Met l'index de recherche à jour pour ces pièces (sans jamais lever d'erreur).

    L'index n'est qu'un cache : en cas d'échec, ``openparts-search reindex`` le
    reconstruit.
    """
    try:
        pieces = list(await session.scalars(select(Piece).where(Piece.id.in_(piece_ids))))
        documents = await piece_documents(session, pieces)
        await search.upsert(list(documents.values()))
        await search.delete([str(p.id) for p in pieces if p.id not in documents])
    except Exception:
        logger.exception("mise à jour de l'index de recherche impossible")


async def reindex_all(session: AsyncSession, search: SearchIndex, batch: int = 200) -> int:
    """Reconstruit tout l'index depuis la base. Renvoie le nombre de documents."""
    await search.wait(await search.ensure_settings())
    await search.wait(await search.clear())
    count = 0
    offset = 0
    while True:
        pieces = list(
            await session.scalars(select(Piece).order_by(Piece.id).offset(offset).limit(batch))
        )
        if not pieces:
            return count
        documents = list((await piece_documents(session, pieces)).values())
        await search.wait(await search.upsert(documents))
        count += len(documents)
        offset += batch

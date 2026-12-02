"""Consultation du catalogue : liste paginée, fiche d'une pièce, versions."""

from __future__ import annotations

import math
import uuid
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from openparts.api.account_schemas import PieceRef, account_out
from openparts.api.catalog_schemas import (
    BuildOut,
    FileOut,
    MeshOut,
    PieceCard,
    PieceDetail,
    PieceList,
    SimilarCard,
    SlicingOut,
    SourceOut,
    ValidationOut,
    VersionDetail,
    VersionSummary,
)
from openparts.api.deps import SessionDep, get_resources
from openparts.api.schemas import ErrorOut
from openparts.db.models import Artifact, ArtifactKind, BuildJob, Piece
from openparts.manifest import analyze_license
from openparts.services.accounts import managers
from openparts.services.artifacts import download_filename, thumbnail_of
from openparts.services.catalog import (
    ListSort,
    VersionState,
    forks_of,
    list_pieces,
    published_piece,
    similar_pieces,
    source_status,
    version_states,
    versions_of,
)

router = APIRouter(prefix="/pieces", tags=["catalogue"])


async def piece_by_slug(session: AsyncSession, host: str, owner: str, repo: str) -> Piece | None:
    """Pièce désignée par ``hôte/propriétaire/dépôt`` (insensible à la casse)."""
    return await session.scalar(
        select(Piece).where(
            Piece.host == host.lower(), Piece.owner == owner.lower(), Piece.repo == repo.lower()
        )
    )


NOT_FOUND: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorOut, "description": "Introuvable."},
    410: {"model": ErrorOut, "description": "Pièce retirée du catalogue."},
}
#: Message des pièces retirées (demande de l'auteur ou demande légale).
HIDDEN_MESSAGE = "pièce retirée du catalogue"
#: Fichiers proposés au téléchargement, dans l'ordre d'affichage.
FILE_KINDS = (ArtifactKind.STL, ArtifactKind.THREEMF, ArtifactKind.PNG, ArtifactKind.SOURCE)


def visible(piece: Piece | None) -> Piece:
    """La pièce, ou une erreur 404 (inconnue) ou 410 (retirée)."""
    if piece is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "pièce introuvable")
    if piece.hidden_at is not None:
        raise HTTPException(status.HTTP_410_GONE, HIDDEN_MESSAGE)
    return piece


def piece_ref(piece: Piece) -> PieceRef:
    """Lien vers une autre pièce."""
    return PieceRef(id=piece.id, slug=piece.slug, name=piece.name)


def api_url(request: Request, path: str) -> str:
    """Adresse absolue d'un chemin de l'API, publique si ``OPENPARTS_PUBLIC_API_URL`` est
    configurée."""
    public = get_resources(request).settings.public_api_url
    if public is not None:
        return str(public).rstrip("/") + path
    return str(request.base_url).rstrip("/") + path


def file_url(
    request: Request, artifact_id: object, *, inline: bool = False, filename: str | None = None
) -> str:
    """Lien stable vers un fichier (redirection vers une URL signée).

    Avec ``filename``, le lien se termine par le nom du fichier : les trancheurs
    en déduisent le format. L'adresse publique de l'API est utilisée si elle
    est configurée (``OPENPARTS_PUBLIC_API_URL``).
    """
    public = get_resources(request).settings.public_api_url
    path = f"/files/{artifact_id}" + (f"/{quote(filename)}" if filename else "")
    if public is not None:
        url = str(public).rstrip("/") + path
    else:
        url = str(request.url_for("download_file", artifact_id=str(artifact_id)))
        url += f"/{quote(filename)}" if filename else ""
    return f"{url}?inline=true" if inline else url


def card(request: Request, document: dict[str, Any]) -> PieceCard:
    """Carte de pièce à partir d'un document de catalogue."""
    thumbnail = document.get("thumbnail_id")
    return PieceCard.model_validate(
        {
            **document,
            "thumbnail_url": file_url(request, thumbnail, inline=True) if thumbnail else None,
        }
    )


def version_summary(request: Request, state: VersionState) -> VersionSummary:
    """Résumé d'une version."""
    thumbnail = thumbnail_of(state.files)
    version = state.version
    return VersionSummary(
        id=version.id,
        tag=version.tag,
        semver=version.semver,
        commit_sha=version.commit_sha,
        created_at=version.created_at,
        upstream=version.upstream,
        build_status=state.build.status if state.build else None,
        validated=state.validated,
        thumbnail_url=file_url(request, thumbnail.id, inline=True) if thumbnail else None,
    )


def build_out(job: BuildJob | None) -> BuildOut | None:
    """Dernier build."""
    if job is None:
        return None
    return BuildOut(job_id=job.id, status=job.status, error=job.error, finished_at=job.finished_at)


def validation_out(job: BuildJob | None) -> ValidationOut | None:
    """Dernière validation."""
    if job is None:
        return None
    result = job.result or {}
    return ValidationOut(
        job_id=job.id,
        status=job.status,
        passed=result.get("passed"),
        issues=list(result.get("issues") or []),
        mesh=MeshOut.model_validate(result["mesh"]) if result.get("mesh") else None,
        slicing=SlicingOut.model_validate(result["slicing"]) if result.get("slicing") else None,
    )


def files_out(
    request: Request,
    repo: str,
    tag: str,
    files: dict[ArtifactKind, Artifact],
    variant: str | None = None,
) -> list[FileOut]:
    """Fichiers téléchargeables, dans l'ordre d'affichage."""
    outputs: list[FileOut] = []
    for kind in FILE_KINDS:
        artifact = files.get(kind)
        if artifact is None:
            continue
        name = download_filename(
            repo, tag, kind, variant=None if kind is ArtifactKind.SOURCE else variant
        )
        outputs.append(
            FileOut(
                id=artifact.id,
                kind=artifact.kind,
                content_type=artifact.content_type,
                size_bytes=artifact.size_bytes,
                sha256=artifact.sha256,
                filename=name,
                url=file_url(request, artifact.id, filename=name),
            )
        )
    return outputs


def version_detail(request: Request, state: VersionState) -> VersionDetail:
    """Version complète."""
    manifest = state.manifest
    build = build_out(state.build)
    validation = validation_out(state.validation)
    files = files_out(request, state.piece_repo, state.version.tag, state.files)
    return VersionDetail(
        **version_summary(request, state).model_dump(),
        name=manifest.name,
        description=manifest.description,
        translations=dict(manifest.translations),
        license=manifest.license,
        license_free=analyze_license(manifest.license).is_free,
        authors=list(manifest.authors),
        entrypoint=manifest.entrypoint,
        parameters=list(manifest.parameters),
        material=list(manifest.material),
        tolerance_mm=manifest.tolerance_mm,
        print=manifest.print,
        recommended_by=manifest.recommendations_by,
        tags=list(manifest.tags),
        forked_from=manifest.forked_from,
        build=build,
        validation=validation,
        files=files,
    )


async def piece_detail(request: Request, session: SessionDep, piece: Piece) -> PieceDetail:
    """Fiche complète d'une pièce."""
    versions = (await versions_of(session, [piece.id]))[piece.id]
    states = await version_states(session, versions)
    ordered = [states[v.id] for v in versions]
    settings = get_resources(request).settings
    origin = await published_piece(session, piece.forked_from_id)
    forks = await forks_of(session, piece.id)
    accounts = (await managers(session, [piece.id]))[piece.id]
    return PieceDetail(
        id=piece.id,
        slug=piece.slug,
        repo_url=piece.repo_url,
        name=piece.name,
        description=piece.description,
        translations=dict(ordered[0].manifest.translations) if ordered else {},
        license=piece.license,
        tags=list(piece.tags),
        forked_from_url=piece.forked_from_url,
        forked_from=piece_ref(origin) if origin is not None else None,
        forks=[piece_ref(fork) for fork in forks],
        managers=[account_out(account, settings) for account in accounts],
        created_at=piece.created_at,
        indexed_at=piece.indexed_at,
        source=SourceOut(
            status=source_status(piece, settings.source_missing_after),
            checked_at=piece.checked_at,
            unreachable_since=piece.unreachable_since,
        ),
        hook_url=api_url(request, f"/hooks/{piece.slug}"),
        latest=version_detail(request, ordered[0]) if ordered else None,
        versions=[version_summary(request, state) for state in ordered],
    )


@router.get("", summary="Lister les pièces", response_model=PieceList, name="list_pieces")
async def list_catalog(
    request: Request,
    session: SessionDep,
    page: Annotated[int, Query(ge=1, le=10_000, description="Numéro de page, à partir de 1.")] = 1,
    per_page: Annotated[int, Query(ge=1, le=100, description="Pièces par page.")] = 20,
    sort: Annotated[
        ListSort,
        Query(description="« recent » : dernière indexation d'abord ; « name » : par nom."),
    ] = "recent",
) -> PieceList:
    """Pièces publiées (au moins une version), paginées.

    Pour chercher ou filtrer (tags, licence, matière), utilisez `GET /search`.
    """
    documents, total = await list_pieces(session, page=page, per_page=per_page, sort=sort)
    return PieceList(
        items=[card(request, d) for d in documents],
        total=total,
        page=page,
        per_page=per_page,
        pages=math.ceil(total / per_page),
    )


@router.get(
    "/by-slug/{host}/{owner}/{repo}",
    summary="Fiche d'une pièce par son identifiant lisible",
    response_model=PieceDetail,
    responses=NOT_FOUND,
)
async def get_piece_by_slug(
    request: Request, session: SessionDep, host: str, owner: str, repo: str
) -> PieceDetail:
    """Fiche d'une pièce désignée par `hôte/propriétaire/dépôt`, par exemple
    `github.com/atelier/cale-de-porte` (adresses lisibles du site)."""
    piece = visible(await piece_by_slug(session, host, owner, repo))
    return await piece_detail(request, session, piece)


@router.get(
    "/{piece_id}", summary="Fiche d'une pièce", response_model=PieceDetail, responses=NOT_FOUND
)
async def get_piece(request: Request, session: SessionDep, piece_id: uuid.UUID) -> PieceDetail:
    """Métadonnées, dernière version détaillée (paramètres, licence, validation,
    fichiers) et historique des versions."""
    piece = visible(await session.get(Piece, piece_id))
    return await piece_detail(request, session, piece)


@router.get(
    "/{piece_id}/similar",
    summary="Pièces semblables",
    response_model=list[SimilarCard],
    responses=NOT_FOUND,
)
async def get_similar(
    request: Request,
    session: SessionDep,
    piece_id: uuid.UUID,
    limit: Annotated[int, Query(ge=1, le=20, description="Nombre maximal de pièces.")] = 6,
) -> list[SimilarCard]:
    """Pièces publiées dont la vignette ressemble le plus à celle de la pièce, de la
    plus proche à la moins proche. Liste vide si la pièce n'a pas encore de vecteur
    de similarité (calculé à la validation de sa dernière version)."""
    piece = visible(await session.get(Piece, piece_id))
    return [
        SimilarCard.model_validate(
            {**card(request, document).model_dump(), "score": round(score, 4)}
        )
        for document, score in await similar_pieces(session, piece, limit)
    ]


@router.get(
    "/{piece_id}/versions",
    summary="Versions d'une pièce",
    response_model=list[VersionSummary],
    responses=NOT_FOUND,
)
async def list_versions(
    request: Request, session: SessionDep, piece_id: uuid.UUID
) -> list[VersionSummary]:
    """Toutes les versions (une par tag git), de la plus récente à la plus ancienne."""
    visible(await session.get(Piece, piece_id))
    versions = (await versions_of(session, [piece_id]))[piece_id]
    states = await version_states(session, versions)
    return [version_summary(request, states[v.id]) for v in versions]


@router.get(
    "/{piece_id}/versions/{tag}",
    summary="Détail d'une version",
    response_model=VersionDetail,
    responses=NOT_FOUND,
)
async def get_version(
    request: Request, session: SessionDep, piece_id: uuid.UUID, tag: str
) -> VersionDetail:
    """Manifeste, build, validation et fichiers d'une version, désignée par son tag."""
    visible(await session.get(Piece, piece_id))
    versions = (await versions_of(session, [piece_id]))[piece_id]
    version = next((v for v in versions if v.tag == tag), None)
    if version is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "version introuvable")
    states = await version_states(session, [version])
    return version_detail(request, states[version.id])

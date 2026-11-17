"""Modèles de données : pièces, versions, jobs de build et fichiers produits.

- :class:`Piece` : un dépôt git de pièce, identifié par ``hôte/propriétaire/dépôt``.
- :class:`Version` : une version publiée, une par tag git, avec son manifeste.
- :class:`BuildJob` : une tâche (indexation, build, validation), son statut et son journal.
- :class:`Artifact` : un fichier produit (STL, 3MF, vignette, rapport) dans le stockage objet.

Les fichiers produits ne sont qu'un cache : tout peut être régénéré depuis la source.
"""

from __future__ import annotations

import datetime as dt
import uuid
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from openparts.db.base import Base, Timestamps, UuidPrimaryKey


def _enum(enum: type[StrEnum], name: str) -> Enum:
    """Enum stockée en texte avec contrainte CHECK (plus simple à faire évoluer qu'un type PG)."""
    return Enum(
        enum,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=16,
        values_callable=lambda members: [m.value for m in members],
        validate_strings=True,
    )


class JobKind(StrEnum):
    """Nature d'un job."""

    INDEX = "index"
    BUILD = "build"
    VALIDATE = "validate"


class JobStatus(StrEnum):
    """Cycle de vie d'un job : queued → running → succeeded | failed."""

    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"

    @property
    def is_finished(self) -> bool:
        """Vrai pour un état terminal."""
        return self in (JobStatus.SUCCEEDED, JobStatus.FAILED)


class ArtifactKind(StrEnum):
    """Type de fichier produit."""

    STL = "stl"
    THREEMF = "3mf"
    PNG = "png"
    REPORT = "report"


class Piece(UuidPrimaryKey, Timestamps, Base):
    """Une pièce : un dépôt git public contenant un ``piece.yaml``."""

    __tablename__ = "pieces"
    __table_args__ = (
        UniqueConstraint("host", "owner", "repo"),
        Index("ix_pieces_tags", "tags", postgresql_using="gin"),
    )

    repo_url: Mapped[str] = mapped_column(String(500), unique=True)
    """URL https normalisée du dépôt."""
    host: Mapped[str] = mapped_column(String(253))
    owner: Mapped[str] = mapped_column(String(100))
    repo: Mapped[str] = mapped_column(String(100))

    # Champs recopiés du manifeste de la dernière version, vides avant la première indexation.
    name: Mapped[str | None] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text)
    license: Mapped[str | None] = mapped_column(String(200))
    tags: Mapped[list[str]] = mapped_column(
        ARRAY(String(32)), default=list, server_default=text("'{}'")
    )

    forked_from_url: Mapped[str | None] = mapped_column(String(500))
    forked_from_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("pieces.id", ondelete="SET NULL"), index=True
    )
    indexed_at: Mapped[dt.datetime | None]

    versions: Mapped[list[Version]] = relationship(
        back_populates="piece", cascade="all, delete-orphan", passive_deletes=True
    )
    jobs: Mapped[list[BuildJob]] = relationship(
        back_populates="piece", cascade="all, delete-orphan", passive_deletes=True
    )

    @property
    def slug(self) -> str:
        """Identifiant lisible : ``hôte/propriétaire/dépôt``."""
        return f"{self.host}/{self.owner}/{self.repo}"


class Version(UuidPrimaryKey, Base):
    """Une version d'une pièce, issue d'un tag git."""

    __tablename__ = "versions"
    __table_args__ = (
        UniqueConstraint("piece_id", "tag"),
        UniqueConstraint("piece_id", "semver"),
        CheckConstraint("char_length(commit_sha) IN (40, 64)", name="commit_sha_length"),
    )

    piece_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pieces.id", ondelete="CASCADE"))
    tag: Mapped[str] = mapped_column(String(255))
    semver: Mapped[str] = mapped_column(String(100))
    commit_sha: Mapped[str] = mapped_column(String(64))
    """SHA du commit (40 caractères en SHA-1, 64 en SHA-256)."""
    manifest: Mapped[dict[str, Any]]
    """Manifeste validé, tel que sérialisé par le modèle Pydantic."""
    created_at: Mapped[dt.datetime] = mapped_column(server_default=text("now()"))

    piece: Mapped[Piece] = relationship(back_populates="versions")
    artifacts: Mapped[list[Artifact]] = relationship(
        back_populates="version", cascade="all, delete-orphan", passive_deletes=True
    )


class BuildJob(UuidPrimaryKey, Base):
    """Une tâche asynchrone et son journal."""

    __tablename__ = "build_jobs"
    __table_args__ = (
        Index("ix_build_jobs_piece_created", "piece_id", "created_at"),
        Index(
            "ix_build_jobs_active",
            "status",
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
        CheckConstraint(
            "kind = 'index' OR version_id IS NOT NULL", name="version_required_for_build"
        ),
    )

    kind: Mapped[JobKind] = mapped_column(_enum(JobKind, "job_kind"))
    status: Mapped[JobStatus] = mapped_column(
        _enum(JobStatus, "job_status"), default=JobStatus.QUEUED
    )
    piece_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pieces.id", ondelete="CASCADE"))
    version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("versions.id", ondelete="CASCADE"), index=True
    )
    attempts: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    log: Mapped[str] = mapped_column(Text, default="", server_default=text("''"))
    """Journal du job, tronqué à une taille raisonnable."""
    error: Mapped[str | None] = mapped_column(Text)
    """Message d'erreur lisible, si le job a échoué."""
    result: Mapped[dict[str, Any] | None]
    """Résultat structuré : erreurs du manifeste, mesures de validation, estimations…"""
    message_id: Mapped[str | None] = mapped_column(String(64))
    """Identifiant du message Dramatiq."""

    created_at: Mapped[dt.datetime] = mapped_column(server_default=text("now()"))
    started_at: Mapped[dt.datetime | None]
    finished_at: Mapped[dt.datetime | None]

    piece: Mapped[Piece] = relationship(back_populates="jobs")
    version: Mapped[Version | None] = relationship()


class Artifact(UuidPrimaryKey, Base):
    """Fichier produit par un build, rangé dans le stockage objet."""

    __tablename__ = "artifacts"
    __table_args__ = (
        UniqueConstraint("version_id", "kind", "parameters_hash"),
        CheckConstraint("size_bytes >= 0", name="size_positive"),
        CheckConstraint("char_length(sha256) = 64", name="sha256_length"),
        CheckConstraint("char_length(parameters_hash) = 64", name="parameters_hash_length"),
    )

    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("versions.id", ondelete="CASCADE"))
    build_job_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("build_jobs.id", ondelete="SET NULL"), index=True
    )
    kind: Mapped[ArtifactKind] = mapped_column(_enum(ArtifactKind, "artifact_kind"))
    parameters_hash: Mapped[str] = mapped_column(String(64))
    """SHA-256 des valeurs de paramètres utilisées (JSON canonique)."""
    storage_key: Mapped[str] = mapped_column(String(1024), unique=True)
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    content_type: Mapped[str] = mapped_column(String(100))
    meta: Mapped[dict[str, Any]] = mapped_column(
        "metadata", default=dict, server_default=text("'{}'::jsonb")
    )
    """Métadonnées libres (dimensions, triangles…). « metadata » est réservé par SQLAlchemy."""
    created_at: Mapped[dt.datetime] = mapped_column(server_default=text("now()"))

    version: Mapped[Version] = relationship(back_populates="artifacts")

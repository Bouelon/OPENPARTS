"""Modèles de données : pièces, versions, jobs de build et fichiers produits.

- :class:`Piece` : un dépôt git de pièce, identifié par ``hôte/propriétaire/dépôt``.
- :class:`Version` : une version publiée, une par tag git, avec son manifeste.
- :class:`BuildJob` : une tâche (indexation, build, validation), son statut et son journal.
- :class:`Account`, :class:`UserSession` : comptes (connexion OAuth sur une forge) et sessions.
- :class:`PieceClaim` : un compte qui gère une pièce (preuve par la forge ou par un tag).
- :class:`Artifact` : un fichier produit (STL, 3MF, vignette, rapport) dans le stockage objet,
  ou l'archive de la source d'une version.
- :class:`ClickCount` : nombre de clics « télécharger » et « ouvrir dans le trancheur » par
  fichier et par jour (agrégé : ni adresse, ni cookie).
- :class:`SearchCount` : textes recherchés, comptés par jour (sans adresse), pour
  savoir quelles pièces manquent au catalogue.

Les fichiers produits ne sont qu'un cache : tout peut être régénéré depuis la source.
La source de chaque version est archivée à l'indexation : la pièce survit à la
disparition de son dépôt d'origine.
"""

from __future__ import annotations

import datetime as dt
import uuid
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    REAL,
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
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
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
    SOURCE = "source"
    """Archive de la source de la version (arbre du dépôt au tag, sans historique)."""
    IMAGE = "image"
    """Image fournie par l'auteur (champ « image » du manifeste), vignette préférée au rendu."""


class UpstreamState(StrEnum):
    """État du tag d'une version dans le dépôt d'origine, à la dernière vérification."""

    PRESENT = "present"
    MOVED = "moved"
    """Le tag désigne désormais un autre commit : la version publiée reste celle d'origine."""
    REMOVED = "removed"
    """Le tag n'existe plus dans le dépôt."""


class ClickAction(StrEnum):
    """Geste compté sur un fichier."""

    DOWNLOAD = "download"
    SLICER = "slicer"


class ClaimMethod(StrEnum):
    """Preuve qu'un compte gère le dépôt d'une pièce."""

    FORGE = "forge"
    """Droits d'administration lus par l'API de la forge, après connexion OAuth."""
    TAG = "tag"
    """Tag ``openparts-verify-<code>`` poussé dans le dépôt (toute forge)."""


class Account(UuidPrimaryKey, Base):
    """Un compte : une identité sur une forge, obtenue par connexion OAuth."""

    __tablename__ = "accounts"
    __table_args__ = (UniqueConstraint("provider", "provider_user_id"),)

    provider: Mapped[str] = mapped_column(String(32))
    """Identifiant du fournisseur configuré (``OPENPARTS_OAUTH_PROVIDERS``)."""
    provider_user_id: Mapped[str] = mapped_column(String(64))
    login: Mapped[str] = mapped_column(String(100))
    name: Mapped[str | None] = mapped_column(String(200))
    avatar_url: Mapped[str | None] = mapped_column(String(500))
    profile_url: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[dt.datetime] = mapped_column(server_default=text("now()"))
    last_login_at: Mapped[dt.datetime | None]


class UserSession(UuidPrimaryKey, Base):
    """Session de connexion ; seule l'empreinte du jeton (cookie) est stockée."""

    __tablename__ = "sessions"

    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[dt.datetime] = mapped_column(server_default=text("now()"))
    expires_at: Mapped[dt.datetime]

    account: Mapped[Account] = relationship()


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

    # Suivi du dépôt d'origine
    checked_at: Mapped[dt.datetime | None]
    """Dernier contact réussi avec le dépôt (liste des tags)."""
    unreachable_since: Mapped[dt.datetime | None]
    """Premier échec de la série en cours ; vide si le dernier contact a réussi."""
    check_failures: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    """Échecs de contact consécutifs."""
    recheck_requested: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    """Nouvelle vérification demandée (webhook) pendant une indexation en cours."""

    # Retrait (demande de l'auteur ou demande légale) : la pièce n'est plus publiée.
    hidden_at: Mapped[dt.datetime | None]
    hidden_reason: Mapped[str | None] = mapped_column(Text)
    hidden_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL")
    )
    """Compte qui a retiré la pièce ; vide : retrait par l'administration."""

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
    upstream: Mapped[UpstreamState] = mapped_column(
        _enum(UpstreamState, "upstream_state"),
        default=UpstreamState.PRESENT,
        server_default=UpstreamState.PRESENT.value,
    )
    upstream_changed_at: Mapped[dt.datetime | None]
    """Date du dernier changement de ``upstream``."""
    embedding: Mapped[list[float] | None] = mapped_column(ARRAY(REAL))
    """Vecteur de similarité de la vignette du build de référence (norme 1)."""
    embedding_model: Mapped[str | None] = mapped_column(String(64))
    """Modèle qui a calculé ``embedding`` : on ne compare que des vecteurs du même modèle."""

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
        CheckConstraint(
            "(parameters IS NULL) = (parameters_hash IS NULL)", name="variant_parameters"
        ),
        Index("ix_build_jobs_variant", "version_id", "parameters_hash"),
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
    parameters: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    """Valeurs des paramètres d'une variante (build et validation) ; vide : valeurs par défaut."""
    parameters_hash: Mapped[str | None] = mapped_column(String(64))
    """Empreinte de ``parameters`` (voir :func:`openparts.services.artifacts.parameters_hash`)."""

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


class PieceClaim(UuidPrimaryKey, Base):
    """Un compte gère une pièce : revendication en attente, ou vérifiée."""

    __tablename__ = "piece_claims"
    __table_args__ = (
        UniqueConstraint("piece_id", "account_id"),
        UniqueConstraint("code"),
    )

    piece_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("pieces.id", ondelete="CASCADE"), index=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    method: Mapped[ClaimMethod] = mapped_column(_enum(ClaimMethod, "claim_method"))
    code: Mapped[str | None] = mapped_column(String(32))
    """Code du tag à pousser (méthode « tag »)."""
    created_at: Mapped[dt.datetime] = mapped_column(server_default=text("now()"))
    expires_at: Mapped[dt.datetime | None]
    """Fin de validité d'une revendication en attente."""
    verified_at: Mapped[dt.datetime | None]

    account: Mapped[Account] = relationship()


class ClickCount(Base):
    """Clics sur un fichier, cumulés par jour : la seule mesure fiable des téléchargements.

    L'aperçu 3D de la fiche charge le même STL que le lien de téléchargement : les
    journaux du serveur ne les distinguent pas. Le site signale donc lui-même les
    clics. Rien n'identifie le visiteur.
    """

    __tablename__ = "click_counts"
    __table_args__ = (CheckConstraint("count > 0", name="count_positive"),)

    day: Mapped[dt.date] = mapped_column(primary_key=True)
    artifact_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("artifacts.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    action: Mapped[ClickAction] = mapped_column(
        _enum(ClickAction, "click_action"), primary_key=True
    )
    count: Mapped[int] = mapped_column(default=1)


class SearchCount(Base):
    """Texte recherché sur le site, compté par jour, avec le nombre de résultats obtenus.

    Sert à repérer les besoins (surtout les recherches sans résultat). Rien n'identifie
    le visiteur ; les lignes de plus de 13 mois sont effacées par le planificateur.
    """

    __tablename__ = "search_counts"
    __table_args__ = (
        CheckConstraint("count > 0", name="count_positive"),
        CheckConstraint("results >= 0", name="results_positive"),
    )

    day: Mapped[dt.date] = mapped_column(primary_key=True)
    query: Mapped[str] = mapped_column(String(100), primary_key=True)
    """Texte normalisé : minuscules, espaces réduits, 100 caractères au plus."""
    count: Mapped[int] = mapped_column(default=1)
    results: Mapped[int] = mapped_column(default=0)
    """Nombre de résultats à la dernière recherche du jour."""

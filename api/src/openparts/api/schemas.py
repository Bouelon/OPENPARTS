"""Modèles des réponses de l'API."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from openparts.db.models import ArtifactKind, JobKind, JobStatus


class PieceIn(BaseModel):
    """Demande d'ajout d'une pièce."""

    model_config = ConfigDict(extra="forbid")

    repo_url: str = Field(
        max_length=500,
        description="URL https du dépôt git public (hôtes autorisés : voir la configuration).",
        examples=["https://github.com/atelier/cale-de-porte"],
    )


class PieceSummary(BaseModel):
    """Pièce, telle que connue après la dernière indexation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str = Field(description="hôte/propriétaire/dépôt")
    repo_url: str
    name: str | None
    description: str | None
    license: str | None
    tags: list[str]
    created_at: dt.datetime
    indexed_at: dt.datetime | None


class JobSummary(BaseModel):
    """État d'un job."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: JobKind
    status: JobStatus
    piece_id: uuid.UUID
    version_id: uuid.UUID | None
    attempts: int
    error: str | None = Field(description="Message d'erreur lisible, si le job a échoué.")
    created_at: dt.datetime
    started_at: dt.datetime | None
    finished_at: dt.datetime | None


class ArtifactOut(BaseModel):
    """Fichier produit, avec son lien de téléchargement signé."""

    id: uuid.UUID
    kind: ArtifactKind
    content_type: str
    size_bytes: int
    sha256: str
    metadata: dict[str, Any]
    download_url: str | None = Field(description="URL signée, valable quelques minutes.")


class JobDetail(JobSummary):
    """Job complet : journal, résultat structuré et fichiers produits."""

    log: str
    result: dict[str, Any] | None
    artifacts: list[ArtifactOut] = Field(default_factory=list)


class RegistrationOut(BaseModel):
    """Réponse à l'ajout d'une pièce."""

    piece: PieceSummary
    job: JobSummary
    created: bool = Field(description="Vrai si la pièce vient d'être créée.")
    queued: bool = Field(
        description="Vrai si une indexation a été lancée (faux si elle était déjà en cours)."
    )


class ErrorOut(BaseModel):
    """Erreur lisible."""

    detail: str

"""Modèles des réponses du catalogue (liste, fiche, versions, recherche)."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from openparts.api.account_schemas import AccountOut, PieceRef
from openparts.db.models import ArtifactKind, JobStatus, UpstreamState
from openparts.manifest import (
    Author,
    Material,
    Parameter,
    PrintSettings,
    RecommendedBy,
    Translation,
)


class _Out(BaseModel):
    model_config = ConfigDict(extra="ignore")


class PieceCard(_Out):
    """Résumé d'une pièce, pour les listes et les résultats de recherche."""

    id: uuid.UUID
    slug: str = Field(description="hôte/propriétaire/dépôt", examples=["github.com/atelier/cale"])
    name: str
    description: str
    translations: dict[str, Translation] = Field(
        default_factory=dict,
        description="Nom et description dans d'autres langues, par code de langue (« en »…).",
    )
    license: str = Field(description="Expression SPDX de la dernière version.")
    license_free: bool = Field(description="Faux pour une licence « pas d'usage commercial ».")
    tags: list[str]
    materials: list[Material]
    authors: list[str]
    latest_version: str = Field(description="Tag git de la dernière version.")
    versions_count: int
    validated: bool | None = Field(
        description="Verdict de la validation de la dernière version (null : pas encore validée)."
    )
    print_time_s: int | None = Field(description="Temps d'impression estimé, en secondes.")
    filament_g: float | None = Field(description="Filament estimé, en grammes.")
    size_mm: list[float] | None = Field(description="Dimensions X, Y, Z en mm.")
    thumbnail_url: str | None = Field(
        description=(
            "Vignette : image fournie par l'auteur, sinon rendu PNG (redirection vers une URL "
            "signée)."
        )
    )


class SimilarCard(PieceCard):
    """Pièce semblable, avec la proximité de son aspect."""

    score: float = Field(
        description="Proximité des vignettes (cosinus de 0 à 1 ; 1 : identiques).", ge=-1, le=1
    )


class PieceList(_Out):
    """Page de pièces."""

    items: list[PieceCard]
    total: int
    page: int
    per_page: int
    pages: int


class SearchOut(PieceList):
    """Résultats de recherche, avec la répartition des facettes."""

    query: str
    facets: dict[str, dict[str, int]] = Field(
        description="Nombre de résultats par valeur : tags, licenses, materials.",
        examples=[{"tags": {"maison": 3}, "licenses": {"MIT": 2}, "materials": {"PLA": 3}}],
    )


class FileOut(_Out):
    """Fichier téléchargeable."""

    id: uuid.UUID
    kind: ArtifactKind
    content_type: str
    size_bytes: int
    sha256: str
    filename: str = Field(
        description="Nom proposé au téléchargement.", examples=["cale-v1.0.0.3mf"]
    )
    url: str = Field(
        description="Lien stable, terminé par le nom du fichier ; redirige vers une URL signée."
    )


class BuildOut(_Out):
    """Dernier build d'une version."""

    job_id: uuid.UUID
    status: JobStatus
    error: str | None
    finished_at: dt.datetime | None


class MeshOut(_Out):
    """Mesures du maillage (trimesh)."""

    watertight: bool
    winding_consistent: bool
    volume_mm3: float
    area_mm2: float
    size_mm: list[float]
    triangles: int


class SlicingOut(_Out):
    """Estimation d'impression (profil générique, PLA 1,75 mm)."""

    ok: bool
    print_time_s: int | None = None
    print_time: str | None = None
    filament_g: float | None = None
    filament_mm: float | None = None
    settings: dict[str, Any] | None = None
    error: str | None = None


class ValidationOut(_Out):
    """Dernière validation d'une version."""

    job_id: uuid.UUID
    status: JobStatus
    passed: bool | None = None
    issues: list[str] = Field(default_factory=list)
    mesh: MeshOut | None = None
    slicing: SlicingOut | None = None


class VersionSummary(_Out):
    """Version d'une pièce (un tag git)."""

    id: uuid.UUID
    tag: str
    semver: str
    commit_sha: str
    created_at: dt.datetime
    upstream: UpstreamState = Field(
        description=(
            "Tag dans le dépôt d'origine : « present », « moved » (il désigne un autre commit) "
            "ou « removed ». La version publiée et sa source archivée ne changent jamais."
        )
    )
    build_status: JobStatus | None
    validated: bool | None
    thumbnail_url: str | None


class VersionDetail(VersionSummary):
    """Version complète : manifeste, build, validation et fichiers."""

    name: str
    description: str
    translations: dict[str, Translation] = Field(
        default_factory=dict,
        description="Nom et description dans d'autres langues, par code de langue (« en »…).",
    )
    license: str
    license_free: bool
    authors: list[Author]
    entrypoint: str
    parameters: list[Parameter]
    material: list[Material]
    tolerance_mm: float | None
    print: PrintSettings | None
    recommended_by: RecommendedBy = Field(
        description=(
            "Qui propose « material » et « print » : « author » (l'auteur du modèle) ou "
            "« maintainer » (le mainteneur du dépôt, sans essai de l'auteur)."
        )
    )
    tags: list[str]
    forked_from: str | None
    build: BuildOut | None
    validation: ValidationOut | None
    files: list[FileOut]


class SourceOut(_Out):
    """État du dépôt d'origine de la pièce."""

    status: Literal["available", "unreachable", "missing"] = Field(
        description=(
            "« available » : le dépôt répond ; « unreachable » : échec récent ; « missing » : "
            "introuvable depuis plusieurs vérifications. La pièce reste publiée : la source de "
            "chaque version est archivée (fichier de type « source »)."
        )
    )
    checked_at: dt.datetime | None = Field(description="Dernier contact réussi avec le dépôt.")
    unreachable_since: dt.datetime | None = Field(description="Début de la série d'échecs.")


class PieceDetail(_Out):
    """Fiche d'une pièce : dernière version détaillée et historique des versions."""

    id: uuid.UUID
    slug: str
    repo_url: str
    name: str | None
    description: str | None
    translations: dict[str, Translation] = Field(
        default_factory=dict,
        description=(
            "Nom et description dans d'autres langues (dernière version), "
            "par code de langue (« en »…)."
        ),
    )
    license: str | None
    tags: list[str]
    forked_from_url: str | None = Field(
        description="Dépôt d'origine déclaré dans le manifeste (champ « forked_from »)."
    )
    forked_from: PieceRef | None = Field(
        description="Pièce d'origine, si elle est au catalogue (et publiée)."
    )
    forks: list[PieceRef] = Field(description="Pièces publiées qui dérivent de celle-ci.")
    managers: list[AccountOut] = Field(
        description="Comptes qui gèrent la pièce (droits prouvés sur son dépôt)."
    )
    created_at: dt.datetime
    indexed_at: dt.datetime | None
    source: SourceOut
    hook_url: str = Field(
        description=(
            "Adresse du webhook à déclarer dans la forge (événements « push » ou « tag ») : "
            "chaque nouveau tag est indexé sans attendre la vérification périodique."
        )
    )
    latest: VersionDetail | None = Field(
        description="Dernière version (null : pas encore indexée)."
    )
    versions: list[VersionSummary] = Field(description="Toutes les versions, de la plus récente.")


class VariantIn(BaseModel):
    """Valeurs demandées ; les paramètres absents gardent leur valeur par défaut."""

    model_config = ConfigDict(extra="forbid")

    parameters: dict[str, bool | int | float | str] = Field(
        max_length=100, examples=[{"largeur": 40, "stries": False}]
    )


class VariantOut(_Out):
    """Variante d'une version : valeurs, état de construction et fichiers."""

    parameters_hash: str = Field(description="Empreinte des valeurs (identifiant de la variante).")
    parameters: dict[str, Any] = Field(description="Valeurs complètes utilisées.")
    reference: bool = Field(description="Vrai pour les valeurs par défaut de la version.")
    status: Literal["ready", "building", "failed"]
    error: str | None = Field(description="Erreur lisible, si la construction a échoué.")
    build: BuildOut | None
    validation: ValidationOut | None
    files: list[FileOut]


class HookOut(_Out):
    """Suite donnée à un webhook."""

    status: Literal["queued", "scheduled", "pending", "deferred", "pong"] = Field(
        description=(
            "« queued » : indexation lancée ; « scheduled » : lancée après le délai minimal "
            "entre deux webhooks ; « pending » : une indexation attend déjà ; « deferred » : "
            "relancée à la fin de l'indexation en cours ; « pong » : test de la forge."
        )
    )
    job_id: uuid.UUID | None = None


SortOption = Literal["relevance", "recent", "name"]

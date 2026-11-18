"""Variantes : une version construite avec d'autres valeurs de paramètres.

Le visiteur choisit des valeurs dans les limites déclarées par le manifeste
(type, bornes, choix) ; la variante est construite par le bac à sable, comme la
version de référence, puis validée (maillage, tranchage). Les fichiers sont
rangés sous l'empreinte des valeurs : deux demandes identiques partagent le
même build, et une variante déjà construite est servie tout de suite.

Garde-fous : valeurs contrôlées ici puis de nouveau par le worker, nombre de
variantes en construction plafonné pour toute la plateforme
(``OPENPARTS_VARIANT_QUEUE_LIMIT``), limite de débit par adresse (catégorie
« variant »). Un échec est gardé : la même demande ne relance pas le build.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

from sqlalchemy import func, select

from openparts.db.models import Artifact, ArtifactKind, BuildJob, JobKind, JobStatus
from openparts.manifest import Manifest, Parameter
from openparts.manifest.model import ParameterType
from openparts.services.artifacts import BUILD_OUTPUTS, parameters_hash
from openparts.services.jobs import create_job, dispatch

if TYPE_CHECKING:
    import dramatiq
    from sqlalchemy.ext.asyncio import AsyncSession

    from openparts.config import Settings
    from openparts.db.models import Piece, Version

#: Longueur maximale d'un paramètre texte dans une variante.
MAX_STRING = 200
#: Précision gardée pour un nombre (évite qu'une infinité de valeurs proches
#: donnent une infinité de builds).
DECIMALS = 4

VariantStatus = Literal["ready", "building", "failed"]


class VariantError(ValueError):
    """Valeurs refusées ; le message, en français, est destiné à l'utilisateur."""


class VariantBusyError(Exception):
    """Trop de variantes en construction sur la plateforme : réessayer plus tard."""


@dataclass
class VariantState:
    """Une variante : valeurs, empreinte, jobs et fichiers."""

    parameters: dict[str, Any]
    parameters_hash: str
    reference: bool
    """Vrai pour les valeurs par défaut (build de la version elle-même)."""
    build: BuildJob | None = None
    validation: BuildJob | None = None
    files: dict[ArtifactKind, Artifact] = field(default_factory=dict)

    @property
    def status(self) -> VariantStatus:
        """Prête (fichiers disponibles), en construction, ou en échec."""
        if all(spec.kind in self.files for spec in BUILD_OUTPUTS):
            return "ready"
        if self.build is not None and self.build.status is JobStatus.FAILED:
            return "failed"
        return "building"

    @property
    def error(self) -> str | None:
        """Erreur lisible du build, s'il a échoué."""
        return self.build.error if self.status == "failed" and self.build else None


def resolve_parameters(manifest: Manifest, values: Mapping[str, object]) -> dict[str, Any]:
    """Valeurs complètes de la variante : valeurs par défaut, remplacées par celles reçues.

    Lève :class:`VariantError` pour un paramètre inconnu ou une valeur hors limites.
    Une valeur égale à la valeur par défaut garde la forme de celle-ci, pour que
    les valeurs par défaut donnent toujours l'empreinte du build de référence.
    """
    declared = {p.name: p for p in manifest.parameters}
    unknown = sorted(set(values) - set(declared))
    if unknown:
        raise VariantError(f"paramètre inconnu : « {unknown[0][:64]} »")
    result = manifest.default_parameters()
    for name, raw in values.items():
        parameter = declared[name]
        value = _coerce(parameter, raw)
        if not _same(value, parameter.default):
            result[name] = value
    return result


def reference_hash(manifest: Manifest) -> str:
    """Empreinte des valeurs par défaut (build de la version)."""
    return parameters_hash(manifest.default_parameters())


async def variant_state(
    session: AsyncSession, version: Version, parameters: dict[str, Any], params_hash: str
) -> VariantState:
    """État d'une variante d'après ses jobs et ses fichiers."""
    manifest = Manifest.model_validate(version.manifest)
    reference = params_hash == reference_hash(manifest)
    state = VariantState(parameters=parameters, parameters_hash=params_hash, reference=reference)
    job_hash = (
        BuildJob.parameters_hash.is_(None)
        if reference
        else (BuildJob.parameters_hash == params_hash)
    )
    jobs = await session.scalars(
        select(BuildJob)
        .where(BuildJob.version_id == version.id, job_hash)
        .order_by(BuildJob.created_at, BuildJob.id)
    )
    for job in jobs:  # du plus ancien au plus récent : le dernier l'emporte
        if job.kind is JobKind.BUILD:
            state.build = job
        elif job.kind is JobKind.VALIDATE:
            state.validation = job
    artifacts = await session.scalars(
        select(Artifact).where(
            Artifact.version_id == version.id, Artifact.parameters_hash == params_hash
        )
    )
    state.files = {a.kind: a for a in artifacts}
    return state


async def find_variant(
    session: AsyncSession, version: Version, params_hash: str
) -> VariantState | None:
    """Variante connue par son empreinte (None si elle n'a jamais été demandée)."""
    manifest = Manifest.model_validate(version.manifest)
    if params_hash == reference_hash(manifest):
        return await variant_state(session, version, manifest.default_parameters(), params_hash)
    job = await session.scalar(
        select(BuildJob)
        .where(BuildJob.version_id == version.id, BuildJob.parameters_hash == params_hash)
        .order_by(BuildJob.created_at.desc())
        .limit(1)
    )
    if job is None or job.parameters is None:
        return None
    return await variant_state(session, version, dict(job.parameters), params_hash)


async def request_variant(
    session: AsyncSession,
    broker: dramatiq.Broker,
    settings: Settings,
    *,
    piece: Piece,
    version: Version,
    values: Mapping[str, object],
) -> VariantState:
    """Variante demandée : servie si elle existe, sinon construite (build puis validation)."""
    manifest = Manifest.model_validate(version.manifest)
    parameters = resolve_parameters(manifest, values)
    params_hash = parameters_hash(parameters)
    state = await variant_state(session, version, parameters, params_hash)
    if state.reference or state.build is not None or state.status == "ready":
        return state

    building = await session.scalar(
        select(func.count())
        .select_from(BuildJob)
        .where(
            BuildJob.parameters_hash.is_not(None),
            BuildJob.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]),
        )
    )
    if (building or 0) >= settings.variant_queue_limit:
        raise VariantBusyError
    job = await create_job(
        session,
        JobKind.BUILD,
        piece,
        version,
        parameters=parameters,
        parameters_hash=params_hash,
    )
    await dispatch(session, broker, job)
    state.build = job
    return state


def _coerce(parameter: Parameter, raw: object) -> Any:  # noqa: PLR0912 - un cas par type
    label = f"« {parameter.name} »"
    kind = parameter.type
    if kind in {ParameterType.NUMBER, ParameterType.INTEGER}:
        if isinstance(raw, bool) or not isinstance(raw, int | float):
            raise VariantError(f"{label} doit être un nombre")
        if not math.isfinite(raw):
            raise VariantError(f"{label} doit être un nombre fini")
        if kind is ParameterType.INTEGER:
            if isinstance(raw, float) and not raw.is_integer():
                raise VariantError(f"{label} doit être un nombre entier")
            value: Any = int(raw)
        else:
            value = round(float(raw), DECIMALS)
            if value.is_integer():
                value = int(value)
        if parameter.min is not None and value < parameter.min:
            raise VariantError(f"{label} doit être au moins {parameter.min}")
        if parameter.max is not None and value > parameter.max:
            raise VariantError(f"{label} doit être au plus {parameter.max}")
        return value
    if kind is ParameterType.BOOLEAN:
        if not isinstance(raw, bool):
            raise VariantError(f"{label} doit valoir oui ou non")
        return raw
    if kind is ParameterType.STRING:
        if not isinstance(raw, str):
            raise VariantError(f"{label} doit être un texte")
        if len(raw) > MAX_STRING:
            raise VariantError(f"{label} : {MAX_STRING} caractères au plus")
        if any(ord(c) < 32 or ord(c) == 127 for c in raw):
            raise VariantError(f"{label} ne doit pas contenir de caractère de contrôle")
        return raw
    choices = parameter.choices if isinstance(parameter.choices, list) else []
    for choice in choices:
        if _same(raw, choice) and isinstance(raw, bool) == isinstance(choice, bool):
            return choice
    raise VariantError(f"{label} ne fait pas partie des choix possibles")


def _same(value: object, other: object) -> bool:
    """Égalité de valeurs, nombres comparés par leur valeur (10 et 10.0)."""
    numbers = (int, float)
    if isinstance(value, bool) or isinstance(other, bool):
        return value is other
    if isinstance(value, numbers) and isinstance(other, numbers):
        return float(value) == float(other)
    return value == other

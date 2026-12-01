"""Vecteur de similarité d'une version, calculé à la validation.

La vignette du build de référence (valeurs par défaut) est passée au bac à
sable (tâche « embed » : DINOv2-small en ONNX, sans réseau), qui écrit un
vecteur de norme 1. Le site s'en sert pour proposer des pièces qui se
ressemblent. Le calcul est facultatif : un échec est noté au journal, la
validation n'en dépend pas.
"""

from __future__ import annotations

import asyncio
import json
import math
from typing import TYPE_CHECKING

from sqlalchemy import select

from openparts.db.models import Artifact, ArtifactKind, BuildJob, Version
from openparts_worker.building import checked_output
from openparts_worker.sandbox import SandboxError

if TYPE_CHECKING:
    from pathlib import Path

    from sqlalchemy.ext.asyncio import AsyncSession

    from openparts_worker.context import WorkerContext
    from openparts_worker.jobs import JobLog

EMBEDDING_DIM = 768
MAX_EMBEDDING_BYTES = 64 * 1024
MAX_MODEL_LENGTH = 64


class EmbeddingError(ValueError):
    """Résultat du bac à sable inutilisable."""


def parse_embedding(raw: str) -> tuple[str, list[float]]:
    """Lit ``embedding.json`` (écrit par du code du bac à sable : contrôle strict)."""
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise EmbeddingError("JSON illisible") from exc
    if not isinstance(data, dict):
        raise EmbeddingError("objet JSON attendu")
    model, vector = data.get("model"), data.get("vector")
    if not isinstance(model, str) or not 0 < len(model) <= MAX_MODEL_LENGTH:
        raise EmbeddingError("nom de modèle invalide")
    if not isinstance(vector, list) or len(vector) != EMBEDDING_DIM:
        raise EmbeddingError(f"vecteur de {EMBEDDING_DIM} nombres attendu")
    values: list[float] = []
    for value in vector:
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise EmbeddingError("valeur non numérique")
        if not math.isfinite(value):
            raise EmbeddingError("valeur non finie")
        values.append(float(value))
    norm = math.sqrt(sum(v * v for v in values))
    if not 0.99 <= norm <= 1.01:
        raise EmbeddingError("vecteur non normalisé")
    return model, values


async def compute_embedding(
    session: AsyncSession,
    job: BuildJob,
    version: Version,
    *,
    params_hash: str,
    root: Path,
    log: JobLog,
    context: WorkerContext,
) -> bool:
    """Calcule et enregistre le vecteur de la version ; vrai si c'est fait.

    ``params_hash`` désigne le build de référence ; ``root`` est le dossier du job,
    avec ses sous-dossiers ``in`` et ``out``. Seul le build de référence compte :
    rien n'est fait pour une variante.
    """
    if job.parameters is not None or context.sandbox is None:
        return False
    thumbnail = await session.scalar(
        select(Artifact).where(
            Artifact.version_id == version.id,
            Artifact.kind == ArtifactKind.PNG,
            Artifact.parameters_hash == params_hash,
        )
    )
    if thumbnail is None:
        log.add("similarité : pas de vignette, vecteur non calculé")
        return False
    local = root / "in" / "thumbnail.png"
    await asyncio.to_thread(context.storage.download_file, thumbnail.storage_key, local)
    try:
        run = await context.sandbox.run(job.id, "embed")
    except SandboxError as exc:
        log.add(f"similarité : bac à sable indisponible ({exc})")
        return False
    if not run.ok:
        log.add(f"similarité : {run.explain('le calcul du vecteur')}")
        return False
    try:
        path = checked_output(root / "out", "embedding.json", MAX_EMBEDDING_BYTES)
        model, vector = parse_embedding(path.read_text(encoding="utf-8", errors="replace"))
    except Exception as exc:  # noqa: BLE001 (facultatif : tout échec est seulement noté)
        log.add(f"similarité : résultat refusé ({exc})")
        return False
    version.embedding = vector
    version.embedding_model = model
    log.add(f"similarité : vecteur calculé ({model}, {run.duration_s:g} s)")
    return True

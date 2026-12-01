"""Validation d'une version construite.

1. **Maillage** (trimesh) : étanchéité, orientation cohérente des faces,
   volume, surface, dimensions, nombre de triangles.
2. **Tranchage** (PrusaSlicer, dans le bac à sable) : temps d'impression et
   filament estimés, avec les réglages recommandés par le manifeste.

Le job réussit dès que la validation a pu être menée ; son verdict
(``passed``) et les problèmes détectés sont dans le résultat.
"""

from __future__ import annotations

import asyncio
import re
import shutil
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import trimesh
from sqlalchemy import select

from openparts.db.models import Artifact, ArtifactKind, BuildJob, Version
from openparts.manifest import Manifest, Supports
from openparts.services.artifacts import parameters_hash
from openparts_worker.building import checked_output, job_dir, prepare_dirs
from openparts_worker.jobs import JobError, JobLog
from openparts_worker.sandbox import SandboxError
from openparts_worker.similarity import compute_embedding

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from openparts_worker.context import WorkerContext

#: Volume d'impression du profil de tranchage par défaut (mm).
BED_MM = (250.0, 210.0, 220.0)
MAX_SLICE_STATS_BYTES = 64 * 1024
DEFAULT_LAYER_HEIGHT_MM = 0.2
DEFAULT_INFILL_PERCENT = 20


@dataclass
class MeshReport:
    """Mesures du maillage."""

    watertight: bool
    winding_consistent: bool
    volume_mm3: float
    area_mm2: float
    size_mm: list[float]
    triangles: int
    vertices: int
    euler_number: int
    issues: list[str] = field(default_factory=list)


def analyze_mesh(path: Path) -> MeshReport:
    """Analyse un fichier STL."""
    mesh = trimesh.load_mesh(str(path), file_type="stl", process=True)
    if len(mesh.faces) == 0:
        return MeshReport(False, False, 0.0, 0.0, [0.0, 0.0, 0.0], 0, 0, 0, ["maillage vide"])
    extents = [round(float(x), 3) for x in np.asarray(mesh.extents)]
    watertight = bool(mesh.is_watertight)
    report = MeshReport(
        watertight=watertight,
        winding_consistent=bool(mesh.is_winding_consistent),
        volume_mm3=round(abs(float(mesh.volume)), 3) if watertight else 0.0,
        area_mm2=round(float(mesh.area), 3),
        size_mm=extents,
        triangles=len(mesh.faces),
        vertices=len(mesh.vertices),
        euler_number=int(mesh.euler_number),
    )
    if not watertight:
        report.issues.append("le maillage n'est pas étanche (trous ou arêtes non partagées)")
    if not report.winding_consistent:
        report.issues.append("l'orientation des faces est incohérente")
    if watertight and report.volume_mm3 <= 0:
        report.issues.append("volume nul")
    if any(size > bed for size, bed in zip(sorted(extents), sorted(BED_MM), strict=True)):
        report.issues.append(
            "la pièce ne tient pas sur un plateau de "
            f"{BED_MM[0]:g} × {BED_MM[1]:g} × {BED_MM[2]:g} mm"
        )
    return report


_TIME_RE = re.compile(r"(\d+)\s*([dhms])")


def parse_duration(text: str) -> int | None:
    """« 1d 2h 3m 4s » → secondes."""
    units = {"d": 86400, "h": 3600, "m": 60, "s": 1}
    found = _TIME_RE.findall(text)
    if not found:
        return None
    return sum(int(value) * units[unit] for value, unit in found)


def parse_slice_stats(text: str) -> dict[str, Any]:
    """Statistiques des commentaires du G-code de PrusaSlicer."""
    stats: dict[str, Any] = {}
    for line in text.splitlines():
        if not line.startswith("; ") or " = " not in line:
            continue
        key, _, value = line[2:].partition(" = ")
        key = key.strip()
        value = value.strip()
        if key == "estimated printing time (normal mode)":
            stats["print_time_s"] = parse_duration(value)
            stats["print_time"] = value
        elif key == "filament used [mm]":
            stats["filament_mm"] = _number(value)
        elif key == "filament used [cm3]":
            stats["filament_cm3"] = _number(value)
        elif key in {"total filament used [g]", "filament used [g]"}:
            stats["filament_g"] = _number(value)
    return stats


def _number(value: str) -> float | None:
    try:
        return round(float(value.split(",", maxsplit=1)[0]), 2)
    except ValueError:
        return None


async def validate_version(
    session: AsyncSession, job: BuildJob, log: JobLog, context: WorkerContext
) -> dict[str, Any]:
    """Corps du job de validation."""
    if context.sandbox is None:
        raise JobError("bac à sable non configuré (OPENPARTS_RUNNER_TOKEN manquant)")
    version = await session.get_one(Version, job.version_id)
    manifest = Manifest.model_validate(version.manifest)
    params_hash = job.parameters_hash or parameters_hash(manifest.default_parameters())
    stl = await session.scalar(
        select(Artifact).where(
            Artifact.version_id == version.id,
            Artifact.kind == ArtifactKind.STL,
            Artifact.parameters_hash == params_hash,
        )
    )
    if stl is None:
        raise JobError("aucun STL à valider : le build de cette version n'a pas abouti")

    root = job_dir(context, job)
    try:
        prepare_dirs(root, "in", "out")
        local = root / "in" / "piece.stl"
        await asyncio.to_thread(context.storage.download_file, stl.storage_key, local)

        mesh = await asyncio.to_thread(analyze_mesh, local)
        log.add(
            f"maillage : {mesh.triangles} triangles, {mesh.size_mm[0]:g} × {mesh.size_mm[1]:g} × "
            f"{mesh.size_mm[2]:g} mm, étanche : {'oui' if mesh.watertight else 'non'}, "
            f"volume : {mesh.volume_mm3:g} mm³"
        )
        issues = list(mesh.issues)
        slicing: dict[str, Any] = {"ok": False}

        settings = manifest.print
        layer = (settings.layer_height_mm if settings else None) or DEFAULT_LAYER_HEIGHT_MM
        infill = (
            settings.infill_percent if settings and settings.infill_percent is not None else None
        )
        supports = (settings.supports if settings else None) or Supports.NONE
        options: dict[str, Any] = {
            "layer_height_mm": layer,
            "infill_percent": DEFAULT_INFILL_PERCENT if infill is None else infill,
            "supports": supports.value,
        }
        log.add(
            "PrusaSlicer : couche {layer_height_mm:g} mm, remplissage {infill_percent} %, "
            "supports {supports}".format(**options)
        )
        try:
            run = await context.sandbox.run(job.id, "slice", **options)
        except SandboxError as exc:
            raise JobError(f"bac à sable indisponible : {exc}") from exc
        log.block(f"sortie de PrusaSlicer ({run.duration_s:g} s) :", run.logs or "(vide)")
        if run.ok:
            stats_file = checked_output(root / "out", "slice-stats.txt", MAX_SLICE_STATS_BYTES)
            stats = parse_slice_stats(stats_file.read_text(encoding="utf-8", errors="replace"))
            slicing = {"ok": True, **stats, "settings": options}
            log.add(
                f"estimation : {stats.get('print_time', '?')}, "
                f"{stats.get('filament_g', '?')} g de filament"
            )
        else:
            slicing = {"ok": False, "error": run.explain("PrusaSlicer"), "settings": options}
            issues.append(f"tranchage impossible : {run.explain('PrusaSlicer')}")
        await compute_embedding(
            session, job, version, params_hash=params_hash, root=root, log=log, context=context
        )
    finally:
        shutil.rmtree(root, ignore_errors=True)

    passed = not issues
    log.add("validation réussie" if passed else f"{len(issues)} problème(s) détecté(s)")
    return {"passed": passed, "issues": issues, "mesh": asdict(mesh), "slicing": slicing}

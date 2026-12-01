"""Validation : analyse du maillage (trimesh) et estimation d'impression (PrusaSlicer)."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from openparts.db.models import BuildJob, JobKind, JobStatus, Version
from openparts.services.artifacts import parameters_hash
from openparts_worker.building import build_version
from openparts_worker.context import WorkerContext
from openparts_worker.jobs import run_job
from openparts_worker.validation import (
    analyze_mesh,
    parse_duration,
    parse_slice_stats,
    validate_version,
)
from worker.tests.gitserver import GitServer
from worker.tests.jobfixtures import STATS, FakeSandbox, box_stl, open_stl
from worker.tests.test_building import run_build, setup_version


def write(tmp_path: Path, content: bytes) -> Path:
    path = tmp_path / "piece.stl"
    path.write_bytes(content)
    return path


def test_maillage_etanche(tmp_path: Path) -> None:
    report = analyze_mesh(write(tmp_path, box_stl((20, 10, 5))))
    assert report.watertight is True
    assert report.winding_consistent is True
    assert report.volume_mm3 == pytest.approx(1000)
    assert report.area_mm2 == pytest.approx(700)
    assert report.size_mm == [20.0, 10.0, 5.0]
    assert report.triangles == 12
    assert report.euler_number == 2
    assert report.issues == []


def test_maillage_ouvert(tmp_path: Path) -> None:
    report = analyze_mesh(write(tmp_path, open_stl()))
    assert report.watertight is False
    assert report.volume_mm3 == 0
    assert any("pas étanche" in issue for issue in report.issues)


def test_piece_trop_grande(tmp_path: Path) -> None:
    report = analyze_mesh(write(tmp_path, box_stl((300, 10, 10))))
    assert any("ne tient pas sur un plateau" in issue for issue in report.issues)
    # Une pièce qui tient une fois tournée est acceptée.
    assert analyze_mesh(write(tmp_path, box_stl((10, 240, 20)))).issues == []


def test_maillage_vide(tmp_path: Path) -> None:
    report = analyze_mesh(write(tmp_path, b"solid vide\nendsolid vide\n"))
    assert report.issues == ["maillage vide"]


@pytest.mark.parametrize(
    ("text", "seconds"),
    [("1h 2m 3s", 3723), ("28m 19s", 1699), ("1d 0h 0m 5s", 86405), ("45s", 45), ("?", None)],
)
def test_durees(text: str, seconds: int | None) -> None:
    assert parse_duration(text) == seconds


def test_statistiques_du_g_code() -> None:
    assert parse_slice_stats(STATS) == {
        "filament_mm": 1234.5,
        "filament_cm3": 2.97,
        "filament_g": 3.68,
        "print_time_s": 3723,
        "print_time": "1h 2m 3s",
    }
    assert parse_slice_stats("; filament used [g] = abc\nG1 X0\n") == {"filament_g": None}


async def build_then_validate(
    session: AsyncSession,
    context: WorkerContext,
    git_server: GitServer,
    name: str,
    print_settings: dict[str, object] | None = None,
) -> BuildJob:
    _, _, build = await setup_version(session, context, name, print_settings=print_settings)
    await run_build(session, context, build)
    assert build.status is JobStatus.SUCCEEDED, build.log
    validation = await session.scalar(select(BuildJob).where(BuildJob.kind == JobKind.VALIDATE))
    assert validation is not None
    await run_job(
        session,
        str(validation.id),
        JobKind.VALIDATE,
        lambda s, j, log: validate_version(s, j, log, context),
    )
    return validation


pytestmark_db = pytest.mark.db


@pytestmark_db
async def test_validation_reussie(
    session: AsyncSession, context: WorkerContext, git_server: GitServer, sandbox: FakeSandbox
) -> None:
    job = await build_then_validate(
        session,
        context,
        git_server,
        "valide",
        print_settings={"layer_height_mm": 0.15, "infill_percent": 0, "supports": "buildplate"},
    )
    assert job.status is JobStatus.SUCCEEDED, job.log
    assert job.result is not None
    assert job.result["passed"] is True
    assert job.result["mesh"]["watertight"] is True
    assert job.result["slicing"]["ok"] is True
    assert job.result["slicing"]["filament_g"] == 3.68
    options = next(o for _, task, o in sandbox.calls if task == "slice")
    # Réglages du manifeste, y compris un remplissage nul (à ne pas confondre avec « absent »).
    assert options == {"layer_height_mm": 0.15, "infill_percent": 0, "supports": "buildplate"}


@pytestmark_db
async def test_reglages_par_defaut(
    session: AsyncSession, context: WorkerContext, git_server: GitServer, sandbox: FakeSandbox
) -> None:
    await build_then_validate(session, context, git_server, "defaut")
    options = next(o for _, task, o in sandbox.calls if task == "slice")
    assert options == {"layer_height_mm": 0.2, "infill_percent": 20, "supports": "none"}


@pytestmark_db
async def test_validation_maillage_ouvert(
    session: AsyncSession, context: WorkerContext, git_server: GitServer, sandbox: FakeSandbox
) -> None:
    sandbox.stl = open_stl()
    job = await build_then_validate(session, context, git_server, "ouvert")
    assert job.status is JobStatus.SUCCEEDED
    assert job.result is not None
    assert job.result["passed"] is False
    assert any("pas étanche" in issue for issue in job.result["issues"])


@pytestmark_db
async def test_tranchage_en_echec(
    session: AsyncSession, context: WorkerContext, git_server: GitServer, sandbox: FakeSandbox
) -> None:
    _, _, build = await setup_version(session, context, "tranchage")
    await run_build(session, context, build)
    sandbox.outcome = "timeout"
    validation = await session.scalar(select(BuildJob).where(BuildJob.kind == JobKind.VALIDATE))
    assert validation is not None
    await run_job(
        session,
        str(validation.id),
        JobKind.VALIDATE,
        lambda s, j, log: validate_version(s, j, log, context),
    )
    assert validation.status is JobStatus.SUCCEEDED
    assert validation.result is not None
    assert validation.result["passed"] is False
    assert validation.result["slicing"]["ok"] is False
    assert "PrusaSlicer : délai" in validation.result["issues"][0]


@pytestmark_db
async def test_sans_build_pas_de_validation(
    session: AsyncSession, context: WorkerContext, git_server: GitServer
) -> None:
    piece, version, _ = await setup_version(session, context, "sans-stl")
    job = BuildJob(kind=JobKind.VALIDATE, piece=piece, version=version)
    session.add(job)
    await session.commit()
    await run_job(
        session,
        str(job.id),
        JobKind.VALIDATE,
        lambda s, j, log: validate_version(s, j, log, context),
    )
    assert job.status is JobStatus.FAILED
    assert job.error is not None
    assert "aucun STL" in job.error


def test_import_du_corps_de_build() -> None:
    assert callable(build_version)


@pytestmark_db
async def test_validation_d_une_variante(
    session: AsyncSession, context: WorkerContext, sandbox: FakeSandbox
) -> None:
    """La validation d'une variante mesure le STL de la variante, pas celui de référence."""
    piece, version, reference = await setup_version(session, context, "variante-valide")
    await run_build(session, context, reference)
    sandbox.stl = box_stl((60, 10, 5))
    params = {"largeur": 60}
    build = BuildJob(
        kind=JobKind.BUILD,
        piece=piece,
        version=version,
        parameters=params,
        parameters_hash=parameters_hash(params),
    )
    session.add(build)
    await session.commit()
    await run_build(session, context, build)
    validation = await session.scalar(
        select(BuildJob).where(
            BuildJob.kind == JobKind.VALIDATE, BuildJob.parameters_hash == parameters_hash(params)
        )
    )
    assert validation is not None
    await run_job(
        session,
        str(validation.id),
        JobKind.VALIDATE,
        lambda s, j, log: validate_version(s, j, log, context),
    )
    assert validation.status is JobStatus.SUCCEEDED, validation.log
    assert validation.result is not None
    assert validation.result["mesh"]["size_mm"] == [60.0, 10.0, 5.0]
    # Le vecteur de similarité ne vient que du build de référence.
    assert [task for _, task, _ in sandbox.calls].count("embed") == 0
    assert version.embedding is None


@pytestmark_db
async def test_vecteur_de_similarite(
    session: AsyncSession, context: WorkerContext, git_server: GitServer, sandbox: FakeSandbox
) -> None:
    job = await build_then_validate(session, context, git_server, "similarite")
    assert job.status is JobStatus.SUCCEEDED, job.log
    version = await session.get_one(Version, job.version_id)
    assert version.embedding_model == "modele-essai"
    assert version.embedding is not None
    assert len(version.embedding) == 768
    assert version.embedding[0] == 1.0
    assert "similarité : vecteur calculé (modele-essai" in (job.log or "")


@pytestmark_db
@pytest.mark.parametrize(
    ("embedding", "outcome", "message"),
    [
        (b'{"model": "m", "vector": [1.0]}', "ok", "résultat refusé"),
        (b"pas du JSON", "ok", "résultat refusé"),
        (None, "error", "similarité : le calcul du vecteur a échoué"),
    ],
)
async def test_vecteur_en_echec_sans_effet_sur_la_validation(
    session: AsyncSession,
    context: WorkerContext,
    git_server: GitServer,
    sandbox: FakeSandbox,
    embedding: bytes | None,
    outcome: str,
    message: str,
) -> None:
    if embedding is not None:
        sandbox.embedding = embedding
    _, _, build = await setup_version(session, context, "vecteur-refuse")
    await run_build(session, context, build)
    validation = await session.scalar(select(BuildJob).where(BuildJob.kind == JobKind.VALIDATE))
    assert validation is not None
    original = sandbox.run

    async def run(job_id: object, task: str, **options: object):  # type: ignore[no-untyped-def]
        if task == "embed" and outcome != "ok":
            sandbox.outcome = outcome
        try:
            return await original(job_id, task, **options)  # type: ignore[arg-type]
        finally:
            sandbox.outcome = "ok"

    sandbox.run = run  # type: ignore[method-assign]
    await run_job(
        session,
        str(validation.id),
        JobKind.VALIDATE,
        lambda s, j, log: validate_version(s, j, log, context),
    )
    assert validation.status is JobStatus.SUCCEEDED, validation.log
    assert validation.result is not None
    assert validation.result["passed"] is True
    assert message in (validation.log or "")
    version = await session.get_one(Version, validation.version_id)
    assert version.embedding is None

"""Build d'une version : OpenSCAD produit STL, 3MF et vignette PNG dans le bac à sable.

1. clone du tag, dont le commit doit être celui enregistré à l'indexation ;
2. exécution d'OpenSCAD (paramètres par défaut) par le runner, dans un
   conteneur jetable sans réseau ;
3. contrôle des fichiers produits (présence, taille) ;
4. envoi dans le stockage objet et enregistrement des :class:`Artifact` ;
5. mise en file de la validation.
"""

from __future__ import annotations

import asyncio
import hashlib
import shutil
from pathlib import Path
from typing import TYPE_CHECKING, Any

from sqlalchemy import delete

from openparts.db.models import Artifact, BuildJob, JobKind, Piece, Version
from openparts.manifest import Manifest
from openparts.services.artifacts import BUILD_OUTPUTS, parameters_hash, storage_key
from openparts.services.jobs import create_job, dispatch
from openparts_worker.git import GitError, fetch_tag
from openparts_worker.indexing import git_limits, repo_of, resolve
from openparts_worker.jobs import JobError, JobLog
from openparts_worker.sandbox import SandboxError

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from openparts.repo_url import Resolver
    from openparts_worker.context import WorkerContext

CHUNK = 1024 * 1024


def job_dir(context: WorkerContext, job: BuildJob) -> Path:
    """Dossier de travail du job dans le volume partagé avec les conteneurs de build."""
    return context.settings.builds_dir / str(job.id)


def prepare_dirs(root: Path, *names: str) -> None:
    """Crée les sous-dossiers montés dans le bac à sable."""
    for name in names:
        (root / name).mkdir(parents=True, exist_ok=True)


def checked_output(directory: Path, filename: str, max_bytes: int) -> Path:
    """Fichier produit, vérifié : fichier régulier, non vide, de taille bornée."""
    path = directory / filename
    if path.is_symlink() or not path.is_file():
        raise JobError(f"fichier attendu absent après le build : {filename}")
    size = path.stat().st_size
    if size == 0:
        raise JobError(f"fichier vide après le build : {filename}")
    if size > max_bytes:
        raise JobError(f"fichier trop volumineux : {filename} ({size // (1024 * 1024)} Mo)")
    return path


def sha256_of(path: Path) -> str:
    """Empreinte SHA-256 d'un fichier."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


async def build_version(
    session: AsyncSession,
    job: BuildJob,
    log: JobLog,
    context: WorkerContext,
    *,
    resolver: Resolver | None = None,
) -> dict[str, Any]:
    """Corps du job de build."""
    settings = context.settings
    if context.sandbox is None:
        raise JobError("bac à sable non configuré (OPENPARTS_RUNNER_TOKEN manquant)")
    version = await session.get_one(Version, job.version_id)
    piece = await session.get_one(Piece, job.piece_id)
    manifest = Manifest.model_validate(version.manifest)
    params = manifest.default_parameters()
    params_hash = parameters_hash(params)
    log.add(
        f"version {version.tag} ({version.commit_sha[:12]}), point d'entrée {manifest.entrypoint}"
    )
    if params:
        log.add("paramètres : " + ", ".join(f"{k}={v!r}" for k, v in params.items()))

    root = job_dir(context, job)
    try:
        prepare_dirs(root, "out")
        repo = repo_of(piece, settings)
        address = await resolve(repo, resolver)
        try:
            commit = await fetch_tag(repo, address, version.tag, root / "src", git_limits(settings))
        except GitError as exc:
            raise JobError(str(exc)) from exc
        if commit != version.commit_sha:
            raise JobError(
                f"le tag « {version.tag} » a été déplacé depuis l'indexation "
                f"({version.commit_sha[:12]} → {commit[:12]}) ; publiez une nouvelle version"
            )

        log.add("OpenSCAD : lancement dans le bac à sable")
        try:
            run = await context.sandbox.run(
                job.id, "openscad", entrypoint=manifest.entrypoint, parameters=params
            )
        except SandboxError as exc:
            raise JobError(f"bac à sable indisponible : {exc}") from exc
        log.block(f"sortie d'OpenSCAD ({run.duration_s:g} s) :", run.logs or "(vide)")
        if not run.ok:
            raise JobError(run.explain("OpenSCAD"), {"duration_s": run.duration_s})

        max_bytes = settings.artifact_max_size_mb * 1024 * 1024
        outputs = [
            (spec, checked_output(root / "out", spec.filename, max_bytes)) for spec in BUILD_OUTPUTS
        ]
        await session.execute(
            delete(Artifact).where(
                Artifact.version_id == version.id, Artifact.parameters_hash == params_hash
            )
        )
        files: dict[str, Any] = {}
        for spec, path in outputs:
            key = storage_key(piece.id, version.id, params_hash, spec.kind)
            digest = await asyncio.to_thread(sha256_of, path)
            await asyncio.to_thread(context.storage.upload_file, key, path, spec.content_type)
            size = path.stat().st_size
            session.add(
                Artifact(
                    version_id=version.id,
                    build_job_id=job.id,
                    kind=spec.kind,
                    parameters_hash=params_hash,
                    storage_key=key,
                    size_bytes=size,
                    sha256=digest,
                    content_type=spec.content_type,
                    meta={},
                )
            )
            files[spec.kind.value] = {"size_bytes": size, "sha256": digest}
            log.add(f"envoyé : {spec.filename} ({size} octets)")
        await session.flush()
    finally:
        shutil.rmtree(root, ignore_errors=True)

    validation = await create_job(session, JobKind.VALIDATE, piece, version)
    await dispatch(session, context.broker, validation)
    log.add(f"validation mise en file (job {validation.id})")
    return {
        "parameters": params,
        "parameters_hash": params_hash,
        "duration_s": run.duration_s,
        "files": files,
        "validation_job": str(validation.id),
    }

"""Build d'une version : OpenSCAD produit STL, 3MF et vignette PNG dans le bac à sable.

1. extraction de la source archivée à l'indexation (empreinte vérifiée) : le
   build construit exactement l'arbre indexé, sans accès au dépôt d'origine,
   même si celui-ci a disparu ou si le tag a été déplacé ;
2. exécution d'OpenSCAD (paramètres par défaut) par le runner, dans un
   conteneur jetable sans réseau ;
3. contrôle des fichiers produits (présence, taille) ;
4. envoi dans le stockage objet et enregistrement des :class:`Artifact` ;
5. mise en file de la validation.
"""

from __future__ import annotations

import asyncio
import shutil
from pathlib import Path
from typing import TYPE_CHECKING, Any

from sqlalchemy import delete, select

from openparts.db.models import Artifact, ArtifactKind, BuildJob, JobKind, Piece, Version
from openparts.manifest import Manifest
from openparts.services.artifacts import (
    BUILD_OUTPUTS,
    IMAGE_MAX_BYTES,
    ArtifactFile,
    image_content_type,
    parameters_hash,
    storage_key,
)
from openparts.services.jobs import create_job, dispatch
from openparts.services.variants import VariantError, resolve_parameters
from openparts_worker.archive import ArchiveError, extract_archive, sha256_of
from openparts_worker.git import MAX_FILES, GitError, check_tree
from openparts_worker.jobs import JobError, JobLog
from openparts_worker.sandbox import SandboxError

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from openparts.config import Settings
    from openparts.storage import Storage
    from openparts_worker.context import WorkerContext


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


def job_parameters(manifest: Manifest, job: BuildJob) -> dict[str, Any]:
    """Valeurs à utiliser : celles de la variante, contrôlées de nouveau, ou celles par défaut."""
    if job.parameters is None:
        return manifest.default_parameters()
    try:
        params = resolve_parameters(manifest, job.parameters)
    except VariantError as exc:
        raise JobError(f"valeurs de la variante refusées : {exc}") from exc
    if parameters_hash(params) != job.parameters_hash:
        raise JobError("empreinte de la variante incohérente")
    return params


async def restore_source(
    session: AsyncSession, storage: Storage, settings: Settings, version: Version, root: Path
) -> None:
    """Extrait la source archivée de la version dans ``root/src``, après contrôle."""
    source = await session.scalar(
        select(Artifact).where(
            Artifact.version_id == version.id, Artifact.kind == ArtifactKind.SOURCE
        )
    )
    if source is None:
        raise JobError("source de la version non archivée : relancez l'indexation de la pièce")
    archive = root / "source.tar.gz"
    await asyncio.to_thread(storage.download_file, source.storage_key, archive)
    try:
        if await asyncio.to_thread(sha256_of, archive) != source.sha256:
            raise JobError("archive de la source altérée (empreinte différente)")
        max_bytes = settings.repo_max_size_mb * 1024 * 1024
        await asyncio.to_thread(
            extract_archive, archive, root / "src", max_bytes=max_bytes, max_files=MAX_FILES
        )
        check_tree(root / "src", max_bytes)
    except (ArchiveError, GitError) as exc:
        raise JobError(str(exc)) from exc
    finally:
        archive.unlink(missing_ok=True)


def file_metadata(
    piece: Piece, version: Version, manifest: Manifest, params: dict[str, Any] | None
) -> dict[str, str]:
    """Métadonnées inscrites dans le 3MF : le fichier garde son attribution hors du site.

    Les licences comme CC-BY ou la GPL demandent de citer l'auteur et la licence, et
    de pouvoir retrouver la source exacte : dépôt, tag et commit.
    """
    authors = ", ".join(author.name for author in manifest.authors)
    description = f"Source : {piece.repo_url} ({version.tag}, commit {version.commit_sha})."
    if manifest.forked_from:
        description += f" D'après : {manifest.forked_from}."
    if params:
        description += " Paramètres : " + ", ".join(f"{k}={v}" for k, v in params.items()) + "."
    return {
        "title": manifest.name,
        "designer": authors,
        "copyright": f"© {authors}, licence {manifest.license}",
        "license-terms": manifest.license,
        "description": description + " Construit par OpenParts.",
    }


def author_image(src: Path, image: str) -> tuple[Path, str]:
    """Image de l'auteur dans la source extraite et son type MIME. Lève ValueError."""
    path = src / image
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"image introuvable : « {image} »")
    if not path.resolve().is_relative_to(src.resolve()):
        raise ValueError(f"image hors du dépôt : « {image} »")
    size = path.stat().st_size
    if size > IMAGE_MAX_BYTES:
        raise ValueError(f"image trop lourde : {size} octets (au plus {IMAGE_MAX_BYTES} octets)")
    with path.open("rb") as handle:
        content_type = image_content_type(handle.read(16))
    if content_type is None:
        raise ValueError(f"l'image n'est pas un PNG, un JPEG ou un WebP : « {image} »")
    return path, content_type


def build_outputs(
    root: Path, manifest: Manifest, job: BuildJob, max_bytes: int, log: JobLog
) -> list[tuple[ArtifactFile, Path]]:
    """Fichiers à envoyer : sorties du build, plus l'image de l'auteur pour la version par défaut.

    Une image absente ou invalide n'empêche pas le build : elle est signalée dans le journal.
    """
    outputs = [
        (spec, checked_output(root / "out", spec.filename, max_bytes)) for spec in BUILD_OUTPUTS
    ]
    if manifest.image is not None and job.parameters is None:
        try:
            path, content_type = author_image(root / "src", manifest.image)
        except ValueError as exc:
            log.add(f"image de l'auteur ignorée : {exc}")
        else:
            outputs.append((ArtifactFile(ArtifactKind.IMAGE, path.name, content_type), path))
    return outputs


async def build_version(
    session: AsyncSession, job: BuildJob, log: JobLog, context: WorkerContext
) -> dict[str, Any]:
    """Corps du job de build."""
    settings = context.settings
    if context.sandbox is None:
        raise JobError("bac à sable non configuré (OPENPARTS_RUNNER_TOKEN manquant)")
    version = await session.get_one(Version, job.version_id)
    piece = await session.get_one(Piece, job.piece_id)
    manifest = Manifest.model_validate(version.manifest)
    params = job_parameters(manifest, job)
    params_hash = parameters_hash(params)
    if job.parameters is not None:
        log.add(f"variante {params_hash[:12]}")
    log.add(
        f"version {version.tag} ({version.commit_sha[:12]}), point d'entrée {manifest.entrypoint}"
    )
    if params:
        log.add("paramètres : " + ", ".join(f"{k}={v!r}" for k, v in params.items()))

    root = job_dir(context, job)
    try:
        prepare_dirs(root, "out")
        await restore_source(session, context.storage, settings, version, root)
        log.add("source archivée extraite")

        log.add("OpenSCAD : lancement dans le bac à sable")
        try:
            run = await context.sandbox.run(
                job.id,
                "openscad",
                entrypoint=manifest.entrypoint,
                parameters=params,
                metadata=file_metadata(
                    piece, version, manifest, params if job.parameters is not None else None
                ),
            )
        except SandboxError as exc:
            raise JobError(f"bac à sable indisponible : {exc}") from exc
        log.block(f"sortie d'OpenSCAD ({run.duration_s:g} s) :", run.logs or "(vide)")
        if not run.ok:
            raise JobError(run.explain("OpenSCAD"), {"duration_s": run.duration_s})

        max_bytes = settings.artifact_max_size_mb * 1024 * 1024
        outputs = build_outputs(root, manifest, job, max_bytes, log)
        await session.execute(
            delete(Artifact).where(
                Artifact.version_id == version.id,
                Artifact.parameters_hash == params_hash,
                Artifact.kind.in_([*(spec.kind for spec in BUILD_OUTPUTS), ArtifactKind.IMAGE]),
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

    validation = await create_job(
        session,
        JobKind.VALIDATE,
        piece,
        version,
        parameters=job.parameters,
        parameters_hash=job.parameters_hash,
    )
    await dispatch(session, context.broker, validation)
    log.add(f"validation mise en file (job {validation.id})")
    return {
        "parameters": params,
        "parameters_hash": params_hash,
        "duration_s": run.duration_s,
        "files": files,
        "validation_job": str(validation.id),
    }

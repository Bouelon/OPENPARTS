"""Description des conteneurs de build : images, commandes, montages et limites.

Tout ce qui touche à la sécurité du bac à sable est décidé ici :

- pas de réseau ;
- système de fichiers racine en lecture seule ;
- sources montées en lecture seule (sous-dossier du volume propre au job) ;
- sorties écrites dans un tmpfs de taille bornée, puis copiées par notre
  script dans le dossier de résultats du job ;
- utilisateur non root, aucune capacité, ``no-new-privileges`` ;
- limites de mémoire (sans swap), de CPU et de nombre de processus ;
- durée bornée par le runner, qui tue le conteneur au-delà.
"""

from __future__ import annotations

import math
import re
import uuid
from enum import StrEnum
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Any

from openparts_worker.runner.settings import RunnerSettings

if TYPE_CHECKING:
    from collections.abc import Mapping

SANDBOX_USER = "10001:10001"
SANDBOX_LABEL = "dev.openparts.sandbox"
MAX_PARAMETERS = 100
MAX_STRING_LENGTH = 1000
SLICER_TMPFS_MB = 256
EMBED_TMPFS_MB = 1

_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


class Task(StrEnum):
    """Tâches exécutables."""

    OPENSCAD = "openscad"
    SLICE = "slice"
    EMBED = "embed"


class Supports(StrEnum):
    """Supports d'impression."""

    NONE = "none"
    BUILDPLATE = "buildplate"
    EVERYWHERE = "everywhere"


class SpecError(ValueError):
    """Requête de build invalide."""


def openscad_value(value: object) -> str:
    """Valeur littérale OpenSCAD pour ``-D nom=valeur``."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise SpecError("valeur numérique non finie")
        return repr(value)
    if isinstance(value, str):
        if len(value) > MAX_STRING_LENGTH:
            raise SpecError("texte trop long")
        escaped = (
            value.replace("\\", "\\\\")
            .replace('"', '\\"')
            .replace("\n", "\\n")
            .replace("\r", "\\r")
            .replace("\t", "\\t")
        )
        if any(ord(c) < 32 for c in escaped):
            raise SpecError("caractère de contrôle interdit dans un texte")
        return f'"{escaped}"'
    raise SpecError(f"type de valeur non pris en charge : {type(value).__name__}")


def check_entrypoint(entrypoint: str) -> str:
    """Chemin relatif sûr vers un fichier .scad, renvoyé en absolu sous /src."""
    path = PurePosixPath(entrypoint)
    if (
        not entrypoint
        or path.is_absolute()
        or ".." in path.parts
        or path.suffix != ".scad"
        or "\\" in entrypoint
        or any(ord(c) < 32 for c in entrypoint)
        or len(entrypoint) > 255
    ):
        raise SpecError("point d'entrée invalide")
    return str(PurePosixPath("/src") / path)


#: Métadonnées acceptées dans le 3MF (option ``export-3mf/meta-data-<nom>`` d'OpenSCAD).
METADATA_KEYS = frozenset({"title", "designer", "description", "copyright", "license-terms"})
MAX_METADATA_LENGTH = 2000


def metadata_options(metadata: Mapping[str, str]) -> list[str]:
    """Options OpenSCAD qui inscrivent titre, auteurs, licence… dans le 3MF.

    Chaque valeur devient un argument distinct (aucun shell) ; les caractères de
    contrôle sont remplacés par des espaces.
    """
    options: list[str] = []
    for key, value in metadata.items():
        if key not in METADATA_KEYS:
            raise SpecError(f"métadonnée inconnue : {key!r}")
        if len(value) > MAX_METADATA_LENGTH:
            raise SpecError(f"métadonnée trop longue : {key}")
        clean = " ".join(_CONTROL_RE.sub(" ", value).split())
        if clean:
            options += ["-O", f"export-3mf/meta-data-{key}={clean}"]
    return options


def openscad_command(
    entrypoint: str, parameters: dict[str, Any], metadata: Mapping[str, str] | None = None
) -> list[str]:
    """Commande du script de build dans l'image OpenSCAD."""
    if len(parameters) > MAX_PARAMETERS:
        raise SpecError("trop de paramètres")
    command = ["openparts-build", check_entrypoint(entrypoint)]
    for name, value in parameters.items():
        if not _IDENTIFIER_RE.match(name):
            raise SpecError(f"nom de paramètre invalide : {name!r}")
        command += ["-D", f"{name}={openscad_value(value)}"]
    return command + metadata_options(metadata or {})


def slice_command(layer_height_mm: float, infill_percent: int, supports: Supports) -> list[str]:
    """Commande du script de tranchage dans l'image PrusaSlicer."""
    if not (0 < layer_height_mm <= 1) or not math.isfinite(layer_height_mm):
        raise SpecError("hauteur de couche invalide")
    if not (0 <= infill_percent <= 100):
        raise SpecError("remplissage invalide")
    return ["openparts-slice", f"{layer_height_mm:g}", str(infill_percent), supports.value]


def embed_command() -> list[str]:
    """Commande du calcul du vecteur de similarité (sans argument : la vignette est en /input)."""
    return ["openparts-embed"]


def _volume(
    settings: RunnerSettings, subpath: str, target: str, *, read_only: bool
) -> dict[str, Any]:
    return {
        "Type": "volume",
        "Source": settings.builds_volume,
        "Target": target,
        "ReadOnly": read_only,
        "VolumeOptions": {"Subpath": subpath, "NoCopy": True},
    }


def container_spec(
    settings: RunnerSettings, job_id: uuid.UUID, task: Task, command: list[str]
) -> dict[str, Any]:
    """Corps de ``POST /containers/create`` pour l'API Docker."""
    job = str(job_id)  # UUID validé : aucun caractère de chemin possible
    if task is Task.OPENSCAD:
        image = settings.openscad_image
        mounts = [
            _volume(settings, f"{job}/src", "/src", read_only=True),
            _volume(settings, f"{job}/out", "/results", read_only=False),
        ]
        out_mb = settings.artifact_max_size_mb
    else:
        image = settings.slicer_image if task is Task.SLICE else settings.embed_image
        mounts = [
            _volume(settings, f"{job}/in", "/input", read_only=True),
            _volume(settings, f"{job}/out", "/results", read_only=False),
        ]
        out_mb = SLICER_TMPFS_MB if task is Task.SLICE else EMBED_TMPFS_MB

    memory = settings.build_memory_mb * 1024 * 1024
    host_config: dict[str, Any] = {
        "NetworkMode": "none",
        "ReadonlyRootfs": True,
        "CapDrop": ["ALL"],
        "SecurityOpt": ["no-new-privileges:true"],
        "Privileged": False,
        "Memory": memory,
        "MemorySwap": memory,  # pas de swap
        "NanoCpus": int(settings.build_cpus * 1_000_000_000),
        "PidsLimit": settings.sandbox_pids_limit,
        "Ulimits": [
            {"Name": "nofile", "Soft": 1024, "Hard": 1024},
            {"Name": "core", "Soft": 0, "Hard": 0},
        ],
        "Tmpfs": {
            "/tmp": "rw,noexec,nosuid,nodev,size=64m",  # noqa: S108 (dans le bac à sable)
            "/out": f"rw,noexec,nosuid,nodev,size={out_mb}m,uid=10001,gid=10001,mode=0700",
        },
        "Mounts": mounts,
        "LogConfig": {"Type": "json-file", "Config": {"max-size": "1m", "max-file": "1"}},
        "AutoRemove": False,
    }
    if settings.sandbox_runtime:
        host_config["Runtime"] = settings.sandbox_runtime

    return {
        "Image": image,
        "Cmd": command,
        "User": SANDBOX_USER,
        "Env": ["HOME=/tmp", "XDG_CACHE_HOME=/tmp/.cache", "LANG=C.UTF-8"],
        "WorkingDir": "/tmp",  # noqa: S108 (dans le bac à sable)
        "NetworkDisabled": True,
        "AttachStdout": False,
        "AttachStderr": False,
        "Tty": False,
        "Labels": {SANDBOX_LABEL: "1", f"{SANDBOX_LABEL}.job": job, f"{SANDBOX_LABEL}.task": task},
        "HostConfig": host_config,
    }

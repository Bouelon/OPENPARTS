"""Contexte de worker pour les tests de jobs : vraie base, faux runner, faux stockage."""

from __future__ import annotations

import io
import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import trimesh

from openparts_worker.sandbox import SandboxResult

STATS = """\
; filament used [mm] = 1234.5
; filament used [cm3] = 2.97
; filament used [g] = 3.68
; total filament used [g] = 3.68
; estimated printing time (normal mode) = 1h 2m 3s
"""


def box_stl(size: tuple[float, float, float] = (20, 10, 5)) -> bytes:
    """STL binaire d'un pavé (maillage étanche)."""
    buffer = io.BytesIO()
    trimesh.creation.box(extents=size).export(buffer, file_type="stl")
    return buffer.getvalue()


def open_stl() -> bytes:
    """STL d'un maillage ouvert (une face retirée)."""
    mesh = trimesh.creation.box(extents=(10, 10, 10))
    mesh.update_faces([i != 0 for i in range(len(mesh.faces))])
    buffer = io.BytesIO()
    mesh.export(buffer, file_type="stl")
    return buffer.getvalue()


def unit_embedding(axis: int = 0, model: str = "modele-essai") -> bytes:
    """``embedding.json`` valide : vecteur unitaire de 768 nombres selon ``axis``."""
    vector = [0.0] * 768
    vector[axis] = 1.0
    return json.dumps({"model": model, "vector": vector}).encode()


@dataclass
class FakeSandbox:
    """Runner simulé : écrit les fichiers attendus dans le dossier du job."""

    builds_dir: Path
    outcome: str = "ok"  # ok | timeout | oom | error | missing
    stl: bytes = field(default_factory=box_stl)
    embedding: bytes = field(default_factory=unit_embedding)
    calls: list[tuple[uuid.UUID, str, dict[str, Any]]] = field(default_factory=list)

    async def run(self, job_id: uuid.UUID, task: str, **options: Any) -> SandboxResult:
        self.calls.append((job_id, task, options))
        out = self.builds_dir / str(job_id) / "out"
        if self.outcome == "ok":
            if task == "openscad":
                assert (self.builds_dir / str(job_id) / "src").is_dir()
                (out / "piece.stl").write_bytes(self.stl)
                (out / "piece.3mf").write_bytes(b"PK\x03\x04 3mf")
                (out / "thumbnail.png").write_bytes(b"\x89PNG vignette")
            elif task == "embed":
                assert (self.builds_dir / str(job_id) / "in" / "thumbnail.png").is_file()
                (out / "embedding.json").write_bytes(self.embedding)
            else:
                assert (self.builds_dir / str(job_id) / "in" / "piece.stl").is_file()
                (out / "slice-stats.txt").write_text(STATS)
        elif self.outcome == "missing" and task == "openscad":
            (out / "piece.stl").write_bytes(self.stl)
        return SandboxResult(
            exit_code={"ok": 0, "missing": 0, "error": 1, "timeout": None, "oom": 137}[
                self.outcome
            ],
            timed_out=self.outcome == "timeout",
            oom_killed=self.outcome == "oom",
            duration_s=0.5,
            timeout_s=120,
            logs="== STL\nERROR: syntax error" if self.outcome == "error" else "== terminé",
        )

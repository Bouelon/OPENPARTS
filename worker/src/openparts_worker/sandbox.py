"""Client du runner (bac à sable des builds)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

import httpx


class SandboxError(RuntimeError):
    """Le runner est injoignable ou a refusé la requête."""


@dataclass(frozen=True, slots=True)
class SandboxResult:
    """Résultat d'une exécution dans le bac à sable."""

    exit_code: int | None
    timed_out: bool
    oom_killed: bool
    duration_s: float
    timeout_s: int
    logs: str

    @property
    def ok(self) -> bool:
        """Vrai si le programme s'est terminé normalement avec le code 0."""
        return self.exit_code == 0 and not self.timed_out and not self.oom_killed

    def explain(self, program: str) -> str:
        """Message d'erreur lisible."""
        if self.timed_out:
            return f"{program} : délai de {self.timeout_s} s dépassé, build interrompu"
        if self.oom_killed:
            return f"{program} : mémoire insuffisante, build interrompu"
        return f"{program} a échoué (code {self.exit_code}) ; voir le journal"


class SandboxClient:
    """Appels au runner."""

    def __init__(self, base_url: str, token: str, timeout_s: float) -> None:
        self._client = httpx.AsyncClient(
            base_url=base_url,
            headers={"Authorization": f"Bearer {token}"},
            timeout=httpx.Timeout(timeout_s, connect=10),
        )

    async def run(self, job_id: uuid.UUID, task: str, **options: Any) -> SandboxResult:
        """Exécute une tâche et attend sa fin."""
        try:
            response = await self._client.post(
                "/v1/runs", json={"job_id": str(job_id), "task": task, **options}
            )
        except httpx.HTTPError as exc:
            raise SandboxError(f"runner injoignable ({type(exc).__name__})") from exc
        if response.status_code != 200:
            detail = response.json().get("detail") if response.content else None
            raise SandboxError(f"runner : HTTP {response.status_code} {detail or ''}".strip())
        data = response.json()
        return SandboxResult(
            exit_code=data["exit_code"],
            timed_out=data["timed_out"],
            oom_killed=data["oom_killed"],
            duration_s=data["duration_s"],
            timeout_s=data["timeout_s"],
            logs=data["logs"],
        )

    async def aclose(self) -> None:
        """Ferme les connexions."""
        await self._client.aclose()

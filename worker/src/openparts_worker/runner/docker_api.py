"""Client minimal de l'API Docker Engine (HTTP), limité aux conteneurs."""

from __future__ import annotations

import asyncio
import contextlib
import json
import struct
import time
from dataclasses import dataclass
from typing import Any

import httpx

HEADER = struct.Struct(">BxxxL")
MAX_LOG_BYTES = 256 * 1024


class DockerError(RuntimeError):
    """Erreur renvoyée par l'API Docker."""


@dataclass(frozen=True, slots=True)
class RunOutcome:
    """Résultat d'une exécution de conteneur."""

    exit_code: int | None
    timed_out: bool
    oom_killed: bool
    duration_s: float
    logs: str


def demux_logs(raw: bytes) -> str:
    """Décode le flux multiplexé de ``GET /containers/{id}/logs`` (sans TTY)."""
    chunks: list[bytes] = []
    offset = 0
    while offset + HEADER.size <= len(raw):
        stream, size = HEADER.unpack_from(raw, offset)
        offset += HEADER.size
        if stream not in (0, 1, 2):  # pas un flux multiplexé : texte brut
            return raw.decode("utf-8", "replace")
        chunks.append(raw[offset : offset + size])
        offset += size
    if offset == 0 and raw:
        return raw.decode("utf-8", "replace")
    return b"".join(chunks).decode("utf-8", "replace")


class DockerClient:
    """Opérations sur les conteneurs via le proxy de socket."""

    def __init__(self, client: httpx.AsyncClient, api_version: str) -> None:
        self._client = client
        self._prefix = f"/{api_version}"

    async def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        response = await self._client.request(method, self._prefix + path, **kwargs)
        if response.status_code >= 400:
            try:
                message = response.json().get("message", response.text)
            except (json.JSONDecodeError, AttributeError):
                message = response.text
            raise DockerError(f"{method} {path} : HTTP {response.status_code} {message}"[:500])
        return response

    async def ping(self) -> None:
        """Le démon Docker répond."""
        await self._request("GET", "/containers/json", params={"limit": 1})

    async def create(self, spec: dict[str, Any], name: str) -> str:
        """Crée le conteneur et renvoie son identifiant."""
        response = await self._request(
            "POST", "/containers/create", params={"name": name}, json=spec
        )
        return str(response.json()["Id"])

    async def start(self, container_id: str) -> None:
        """Démarre le conteneur."""
        await self._request("POST", f"/containers/{container_id}/start")

    async def wait(self, container_id: str, timeout_s: float) -> int:
        """Attend la fin du conteneur et renvoie son code de sortie."""
        response = await self._request(
            "POST",
            f"/containers/{container_id}/wait",
            timeout=httpx.Timeout(timeout_s + 10, connect=10),
        )
        return int(response.json().get("StatusCode", -1))

    async def kill(self, container_id: str) -> None:
        """Tue le conteneur (sans erreur s'il est déjà arrêté)."""
        with contextlib.suppress(DockerError):
            await self._request("POST", f"/containers/{container_id}/kill")

    async def inspect(self, container_id: str) -> dict[str, Any]:
        """État détaillé du conteneur."""
        data: dict[str, Any] = (
            await self._request("GET", f"/containers/{container_id}/json")
        ).json()
        return data

    async def logs(self, container_id: str, tail: int) -> str:
        """Dernières lignes de la sortie standard et d'erreur."""
        response = await self._request(
            "GET",
            f"/containers/{container_id}/logs",
            params={"stdout": 1, "stderr": 1, "tail": tail},
        )
        return demux_logs(response.content[-MAX_LOG_BYTES:])

    async def remove(self, container_id: str) -> None:
        """Supprime le conteneur."""
        with contextlib.suppress(DockerError):
            await self._request("DELETE", f"/containers/{container_id}", params={"force": 1})

    async def list_by_label(self, label: str) -> list[str]:
        """Conteneurs (même arrêtés) portant l'étiquette donnée."""
        response = await self._request(
            "GET",
            "/containers/json",
            params={"all": 1, "filters": json.dumps({"label": [label]})},
        )
        return [str(item["Id"]) for item in response.json()]

    async def run(
        self, spec: dict[str, Any], name: str, timeout_s: float, log_tail: int
    ) -> RunOutcome:
        """Crée, lance, attend (au plus ``timeout_s``), collecte les journaux et supprime."""
        container_id = await self.create(spec, name)
        started = time.monotonic()
        timed_out = False
        exit_code: int | None = None
        try:
            await self.start(container_id)
            try:
                async with asyncio.timeout(timeout_s):
                    exit_code = await self.wait(container_id, timeout_s)
            except TimeoutError:
                timed_out = True
                await self.kill(container_id)
            duration = time.monotonic() - started
            state = (await self.inspect(container_id)).get("State", {})
            logs = await self.logs(container_id, log_tail)
            if exit_code is None and not timed_out:  # pragma: no cover - défensif
                exit_code = int(state.get("ExitCode", -1))
            return RunOutcome(
                exit_code=None if timed_out else exit_code,
                timed_out=timed_out,
                oom_killed=bool(state.get("OOMKilled", False)),
                duration_s=round(duration, 2),
                logs=logs,
            )
        finally:
            await self.remove(container_id)

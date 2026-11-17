"""Client de l'API Docker, contre une API simulée."""

from __future__ import annotations

import asyncio
import json
import struct

import httpx
import pytest

from openparts_worker.runner.docker_api import DockerClient, DockerError, demux_logs


def frame(stream: int, text: str) -> bytes:
    payload = text.encode()
    return struct.pack(">BxxxL", stream, len(payload)) + payload


def test_demultiplexage_des_journaux() -> None:
    raw = frame(1, "ligne 1\n") + frame(2, "erreur\n") + frame(1, "fin\n")
    assert demux_logs(raw) == "ligne 1\nerreur\nfin\n"
    assert demux_logs(b"texte brut") == "texte brut"
    assert demux_logs(b"") == ""


class FakeDocker:
    """API Docker simulée : enregistre les appels."""

    def __init__(self, *, wait_s: float = 0, exit_code: int = 0, oom: bool = False) -> None:
        self.calls: list[tuple[str, str]] = []
        self.created: dict[str, object] = {}
        self.wait_s = wait_s
        self.exit_code = exit_code
        self.oom = oom

    async def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/v1.45")
        self.calls.append((request.method, path))
        if path == "/containers/create":
            self.created = json.loads(request.content)
            return httpx.Response(201, json={"Id": "abc123"})
        if path.endswith("/wait"):
            await asyncio.sleep(self.wait_s)
            return httpx.Response(200, json={"StatusCode": self.exit_code})
        if path.endswith("/json") and path.startswith("/containers/abc"):
            return httpx.Response(200, json={"State": {"OOMKilled": self.oom, "ExitCode": 137}})
        if path.endswith("/logs"):
            return httpx.Response(200, content=frame(1, "== STL\n"))
        if path == "/containers/json":
            return httpx.Response(200, json=[{"Id": "vieux1"}, {"Id": "vieux2"}])
        if path == "/containers/inconnu/start":
            return httpx.Response(404, json={"message": "no such container"})
        return httpx.Response(204)

    def client(self) -> DockerClient:
        transport = httpx.MockTransport(self.handler)
        return DockerClient(
            httpx.AsyncClient(transport=transport, base_url="http://docker"), "v1.45"
        )


async def test_execution_normale() -> None:
    fake = FakeDocker(exit_code=0)
    outcome = await fake.client().run({"Image": "x"}, "nom", timeout_s=5, log_tail=100)
    assert outcome.exit_code == 0
    assert outcome.timed_out is False
    assert outcome.oom_killed is False
    assert outcome.logs == "== STL\n"
    assert [c[0] + " " + c[1] for c in fake.calls] == [
        "POST /containers/create",
        "POST /containers/abc123/start",
        "POST /containers/abc123/wait",
        "GET /containers/abc123/json",
        "GET /containers/abc123/logs",
        "DELETE /containers/abc123",
    ]


async def test_delai_depasse_tue_puis_supprime() -> None:
    fake = FakeDocker(wait_s=5)
    outcome = await fake.client().run({"Image": "x"}, "nom", timeout_s=0.2, log_tail=100)
    assert outcome.timed_out is True
    assert outcome.exit_code is None
    assert ("POST", "/containers/abc123/kill") in fake.calls
    assert fake.calls[-1] == ("DELETE", "/containers/abc123")


async def test_manque_de_memoire_signale() -> None:
    fake = FakeDocker(exit_code=137, oom=True)
    outcome = await fake.client().run({"Image": "x"}, "nom", timeout_s=5, log_tail=100)
    assert outcome.oom_killed is True
    assert outcome.exit_code == 137


async def test_erreur_docker_lisible() -> None:
    client = FakeDocker().client()
    with pytest.raises(DockerError, match="HTTP 404 no such container"):
        await client.start("inconnu")


async def test_liste_par_etiquette() -> None:
    fake = FakeDocker()
    assert await fake.client().list_by_label("dev.openparts.sandbox") == ["vieux1", "vieux2"]

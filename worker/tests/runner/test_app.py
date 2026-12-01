"""API HTTP du runner."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest

from openparts_worker.runner.app import create_app
from openparts_worker.runner.docker_api import DockerError, RunOutcome
from openparts_worker.runner.settings import RunnerSettings

TOKEN = "jeton-de-test"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


class FakeClient:
    def __init__(self, *, fail: bool = False) -> None:
        self.runs: list[tuple[dict[str, Any], str, float]] = []
        self.fail = fail
        self.removed: list[str] = []

    async def ping(self) -> None:
        if self.fail:
            raise DockerError("injoignable")

    async def run(
        self, spec: dict[str, Any], name: str, timeout_s: float, log_tail: int
    ) -> RunOutcome:
        if self.fail:
            raise DockerError("création impossible")
        self.runs.append((spec, name, timeout_s))
        return RunOutcome(exit_code=0, timed_out=False, oom_killed=False, duration_s=1.5, logs="ok")


async def make_client(fake: FakeClient) -> AsyncIterator[httpx.AsyncClient]:
    settings = RunnerSettings.model_validate({"runner_token": TOKEN, "build_timeout_s": 30})
    app = create_app(settings, docker=fake)  # type: ignore[arg-type]
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://runner") as client:
            yield client


@pytest.fixture
def fake() -> FakeClient:
    return FakeClient()


@pytest.fixture
async def client(fake: FakeClient) -> AsyncIterator[httpx.AsyncClient]:
    async for http in make_client(fake):
        yield http


def request(**overrides: object) -> dict[str, object]:
    return {"job_id": str(uuid.uuid4()), "task": "openscad", "entrypoint": "a.scad", **overrides}


@pytest.mark.parametrize(
    "headers", [{}, {"Authorization": "Bearer faux"}, {"Authorization": TOKEN}]
)
async def test_jeton_exige(
    client: httpx.AsyncClient, headers: dict[str, str], fake: FakeClient
) -> None:
    response = await client.post("/v1/runs", json=request(), headers=headers)
    assert response.status_code == 401
    assert fake.runs == []


async def test_build_openscad(client: httpx.AsyncClient, fake: FakeClient) -> None:
    body = request(parameters={"largeur": 40})
    response = await client.post("/v1/runs", json=body, headers=AUTH)
    assert response.status_code == 200
    assert response.json() == {
        "exit_code": 0,
        "timed_out": False,
        "oom_killed": False,
        "duration_s": 1.5,
        "timeout_s": 30,
        "logs": "ok",
    }
    [(spec, name, timeout)] = fake.runs
    assert spec["Cmd"] == ["openparts-build", "/src/a.scad", "-D", "largeur=40"]
    assert name.startswith(f"openparts-openscad-{body['job_id']}-")
    assert timeout == 30


async def test_metadonnees_transmises(client: httpx.AsyncClient, fake: FakeClient) -> None:
    body = request(metadata={"license-terms": "MIT"})
    response = await client.post("/v1/runs", json=body, headers=AUTH)
    assert response.status_code == 200
    [(spec, _, _)] = fake.runs
    assert spec["Cmd"] == [
        "openparts-build",
        "/src/a.scad",
        "-O",
        "export-3mf/meta-data-license-terms=MIT",
    ]


async def test_metadonnee_inconnue_refusee(client: httpx.AsyncClient, fake: FakeClient) -> None:
    response = await client.post("/v1/runs", json=request(metadata={"rating": "5"}), headers=AUTH)
    assert response.status_code == 422
    assert fake.runs == []


async def test_tranchage(client: httpx.AsyncClient, fake: FakeClient) -> None:
    body = {
        "job_id": str(uuid.uuid4()),
        "task": "slice",
        "supports": "everywhere",
        "infill_percent": 15,
    }
    assert (await client.post("/v1/runs", json=body, headers=AUTH)).status_code == 200
    assert fake.runs[0][0]["Cmd"] == ["openparts-slice", "0.2", "15", "everywhere"]


async def test_vecteur_de_similarite(client: httpx.AsyncClient, fake: FakeClient) -> None:
    body = {"job_id": str(uuid.uuid4()), "task": "embed"}
    assert (await client.post("/v1/runs", json=body, headers=AUTH)).status_code == 200
    assert fake.runs[0][0]["Cmd"] == ["openparts-embed"]
    assert fake.runs[0][0]["Image"] == "openparts/sandbox-embed:local"


@pytest.mark.parametrize(
    "body",
    [
        request(entrypoint="../a.scad"),
        request(entrypoint=None),
        request(parameters={"$fn": 1}),
        request(task="shell"),
        request(job_id="../../etc"),
        request(image="alpine"),  # champ inconnu : l'appelant ne choisit pas l'image
        {"job_id": str(uuid.uuid4()), "task": "slice", "layer_height_mm": 5},
    ],
)
async def test_requetes_refusees(
    client: httpx.AsyncClient, fake: FakeClient, body: dict[str, object]
) -> None:
    response = await client.post("/v1/runs", json=body, headers=AUTH)
    assert response.status_code == 422
    assert fake.runs == []


async def test_sante() -> None:
    async for http in make_client(FakeClient()):
        assert (await http.get("/health")).json() == {"status": "ok"}
    async for http in make_client(FakeClient(fail=True)):
        assert (await http.get("/health")).status_code == 503
        response = await http.post("/v1/runs", json=request(), headers=AUTH)
        assert response.status_code == 502

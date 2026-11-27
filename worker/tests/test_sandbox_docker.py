"""Bac à sable réel : les garanties sont vérifiées depuis l'intérieur du conteneur.

Ces tests utilisent le démon Docker local (``/var/run/docker.sock``) avec la
description de conteneur du runner (:func:`container_spec`). Ils sont ignorés
si Docker est absent.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest

from openparts_worker.runner.docker_api import DockerClient, RunOutcome
from openparts_worker.runner.settings import RunnerSettings
from openparts_worker.runner.specs import (
    Supports,
    Task,
    container_spec,
    openscad_command,
    slice_command,
)

pytestmark = pytest.mark.docker

SOCKET = Path("/var/run/docker.sock")
PROBE_IMAGE = "alpine:3.22"
OPENSCAD_IMAGE = "openparts/sandbox-openscad:local"
SLICER_IMAGE = "openparts/sandbox-slicer:local"
API = "v1.45"


@pytest.fixture(scope="module")
async def docker() -> AsyncIterator[DockerClient]:
    if not await asyncio.to_thread(SOCKET.exists):
        pytest.skip("Docker absent")
    transport = httpx.AsyncHTTPTransport(uds=str(SOCKET))
    async with httpx.AsyncClient(
        transport=transport, base_url="http://docker", timeout=300
    ) as http:
        try:
            await http.get("/_ping")
        except httpx.HTTPError:
            pytest.skip("Docker injoignable")
        pulled = await http.post(f"/{API}/images/create", params={"fromImage": PROBE_IMAGE})
        if pulled.status_code != 200:  # pragma: no cover - dépend du réseau
            pytest.skip(f"image {PROBE_IMAGE} indisponible")
        yield DockerClient(http, API)


@pytest.fixture(scope="module")
async def volume(docker: DockerClient) -> AsyncIterator[str]:
    """Volume de builds jetable."""
    name = f"openparts-test-builds-{uuid.uuid4().hex[:8]}"
    http = docker._client
    await http.post(f"/{API}/volumes/create", json={"Name": name})
    yield name
    await http.delete(f"/{API}/volumes/{name}", params={"force": 1})


async def prepare_job(docker: DockerClient, volume: str, files: dict[str, str]) -> uuid.UUID:
    """Crée les dossiers du job dans le volume (comme le ferait le worker)."""
    job = uuid.uuid4()
    script = [f"mkdir -p /v/{job}/src /v/{job}/in /v/{job}/out"]
    for name, content in files.items():
        script.append(f"cat > /v/{job}/src/{name} <<'FIN'\n{content}\nFIN")
    script.append(f"chown -R 10001:10001 /v/{job}")
    spec = {
        "Image": PROBE_IMAGE,
        "Cmd": ["sh", "-c", "\n".join(script)],
        "HostConfig": {"Mounts": [{"Type": "volume", "Source": volume, "Target": "/v"}]},
    }
    outcome = await docker.run(spec, f"openparts-test-prep-{job}", 60, 50)
    assert outcome.exit_code == 0, outcome.logs
    return job


def settings(volume: str, **overrides: object) -> RunnerSettings:
    return RunnerSettings.model_validate(
        {
            "runner_token": "x",
            "builds_volume": volume,
            "openscad_image": PROBE_IMAGE,
            "build_memory_mb": 64,
            **overrides,
        }
    )


async def probe(
    docker: DockerClient, volume: str, script: str, *, timeout_s: float = 30, **overrides: object
) -> RunOutcome:
    job = await prepare_job(docker, volume, {"main.scad": "cube(1);"})
    spec = container_spec(settings(volume, **overrides), job, Task.OPENSCAD, ["sh", "-c", script])
    return await docker.run(spec, f"openparts-test-{job}", timeout_s, 200)


async def test_identite_et_privileges(docker: DockerClient, volume: str) -> None:
    outcome = await probe(
        docker, volume, "id -u; id -g; grep -E '^(CapEff|NoNewPrivs)' /proc/self/status"
    )
    assert outcome.exit_code == 0, outcome.logs
    lines = outcome.logs.split()
    assert lines[:2] == ["10001", "10001"]
    assert "0000000000000000" in outcome.logs  # aucune capacité effective
    assert "NoNewPrivs:\t1" in outcome.logs


async def test_aucun_reseau(docker: DockerClient, volume: str) -> None:
    outcome = await probe(
        docker,
        volume,
        "ls /sys/class/net; "
        "wget -q -T 3 -O /dev/null http://1.1.1.1 2>/dev/null && echo JOIGNABLE || echo coupe",
    )
    assert outcome.logs.split() == ["lo", "coupe"], outcome.logs


async def test_systeme_de_fichiers(docker: DockerClient, volume: str) -> None:
    script = """
    touch /racine 2>/dev/null && echo racine-ecrite || echo racine-protegee
    touch /src/x 2>/dev/null && echo src-ecrite || echo src-protegee
    cat /src/main.scad
    touch /results/ok && echo resultats-ecrits
    echo 'echo exec' > /tmp/s.sh; chmod +x /tmp/s.sh; /tmp/s.sh 2>/dev/null || echo tmp-noexec
    ls / | grep -c builds || true
    """
    outcome = await probe(docker, volume, script)
    words = outcome.logs.split()
    assert words[:6] == [
        "racine-protegee",
        "src-protegee",
        "cube(1);",
        "resultats-ecrits",
        "tmp-noexec",
        "0",
    ], outcome.logs


async def test_delai_depasse(docker: DockerClient, volume: str) -> None:
    outcome = await probe(docker, volume, "echo debut; sleep 60", timeout_s=2)
    assert outcome.timed_out is True
    assert outcome.exit_code is None
    assert "debut" in outcome.logs


async def test_memoire_bornee(docker: DockerClient, volume: str) -> None:
    # tail garde tout en mémoire faute de fin de ligne : dépasse vite 64 Mo.
    outcome = await probe(docker, volume, "head -c 500m /dev/zero | tail > /dev/null")
    assert outcome.exit_code != 0
    assert outcome.oom_killed or outcome.exit_code == 137, outcome


async def test_sortie_bornee(docker: DockerClient, volume: str) -> None:
    outcome = await probe(
        docker, volume, "head -c 50m /dev/zero > /out/gros || echo plein", artifact_max_size_mb=10
    )
    assert "plein" in outcome.logs


@pytest.fixture(scope="module")
async def openscad_available(docker: DockerClient) -> None:
    response = await docker._client.get(f"/{API}/images/{OPENSCAD_IMAGE}/json")
    if response.status_code != 200:
        pytest.skip(f"image {OPENSCAD_IMAGE} absente (docker compose build sandbox-openscad)")


@pytest.mark.usefixtures("openscad_available")
async def test_build_openscad_reel(docker: DockerClient, volume: str) -> None:
    job = await prepare_job(docker, volume, {"main.scad": "largeur = 10;\ncube([largeur, 5, 2]);"})
    config = settings(volume, openscad_image=OPENSCAD_IMAGE, build_memory_mb=1024)
    command = openscad_command("main.scad", {"largeur": 30})
    outcome = await docker.run(
        container_spec(config, job, Task.OPENSCAD, command), f"openparts-test-{job}", 120, 200
    )
    assert outcome.exit_code == 0, outcome.logs
    assert "== terminé" in outcome.logs


@pytest.mark.usefixtures("openscad_available")
async def test_boucle_infinie_openscad_interrompue(docker: DockerClient, volume: str) -> None:
    scad = "for (i = [0 : 1e12]) translate([i, 0, 0]) cube(1);"
    job = await prepare_job(docker, volume, {"main.scad": scad})
    config = settings(volume, openscad_image=OPENSCAD_IMAGE, build_memory_mb=512)
    spec = container_spec(config, job, Task.OPENSCAD, openscad_command("main.scad", {}))
    outcome = await docker.run(spec, f"openparts-test-{job}", 5, 50)
    assert outcome.timed_out or outcome.oom_killed or outcome.exit_code != 0, outcome


@pytest.fixture(scope="module")
async def slicer_available(docker: DockerClient) -> None:
    response = await docker._client.get(f"/{API}/images/{SLICER_IMAGE}/json")
    if response.status_code != 200:
        pytest.skip(f"image {SLICER_IMAGE} absente (docker compose build sandbox-slicer)")


def stl_cube(cote: float) -> str:
    """Cube en STL ASCII (12 triangles), posé sur le plateau."""
    c = cote
    p = [(0, 0, 0), (c, 0, 0), (c, c, 0), (0, c, 0), (0, 0, c), (c, 0, c), (c, c, c), (0, c, c)]
    faces = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4),
             (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]  # fmt: skip
    lignes = ["solid cube"]
    for a, b, d in faces:
        lignes += ["facet normal 0 0 0", "outer loop"]
        lignes += [f"vertex {p[i][0]} {p[i][1]} {p[i][2]}" for i in (a, b, d)]
        lignes += ["endloop", "endfacet"]
    return "\n".join([*lignes, "endsolid cube"])


@pytest.mark.usefixtures("slicer_available")
@pytest.mark.parametrize("remplissage", [0, 20, 100])
async def test_tranchage_reel(docker: DockerClient, volume: str, remplissage: int) -> None:
    """PrusaSlicer tranche toute valeur de remplissage permise par le manifeste."""
    job = await prepare_job(docker, volume, {})
    copie = (
        f"mkdir -p /v/{job}/in && cat > /v/{job}/in/piece.stl <<'FIN'\n{stl_cube(10)}\nFIN\n"
        f"chown -R 10001:10001 /v/{job}"
    )
    preparation = {
        "Image": PROBE_IMAGE,
        "Cmd": ["sh", "-c", copie],
        "HostConfig": {"Mounts": [{"Type": "volume", "Source": volume, "Target": "/v"}]},
    }
    prepared = await docker.run(preparation, f"openparts-test-prep-stl-{job}", 60, 50)
    assert prepared.exit_code == 0, prepared.logs

    config = settings(volume, slicer_image=SLICER_IMAGE, build_memory_mb=1024)
    command = slice_command(0.2, remplissage, Supports.NONE)
    outcome = await docker.run(
        container_spec(config, job, Task.SLICE, command), f"openparts-test-{job}", 120, 200
    )
    assert outcome.exit_code == 0, outcome.logs
    assert "estimated printing time" in outcome.logs

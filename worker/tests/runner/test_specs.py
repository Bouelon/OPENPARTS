"""Description des conteneurs de build : chaque garantie de sécurité est vérifiée."""

from __future__ import annotations

import uuid

import pytest

from openparts_worker.runner.settings import RunnerSettings
from openparts_worker.runner.specs import (
    SANDBOX_LABEL,
    SpecError,
    Supports,
    Task,
    check_entrypoint,
    container_spec,
    embed_command,
    metadata_options,
    openscad_command,
    openscad_value,
    slice_command,
)

JOB = uuid.UUID("12345678-1234-5678-1234-567812345678")


def settings(**overrides: object) -> RunnerSettings:
    return RunnerSettings.model_validate({"runner_token": "jeton", **overrides})


@pytest.mark.parametrize("task", list(Task))
def test_garanties_du_bac_a_sable(task: Task) -> None:
    spec = container_spec(settings(), JOB, task, ["x"])
    host = spec["HostConfig"]
    assert spec["User"] == "10001:10001"
    assert spec["NetworkDisabled"] is True
    assert host["NetworkMode"] == "none"
    assert host["ReadonlyRootfs"] is True
    assert host["CapDrop"] == ["ALL"]
    assert host["SecurityOpt"] == ["no-new-privileges:true"]
    assert host["Privileged"] is False
    assert host["Memory"] == 1024 * 1024 * 1024
    assert host["MemorySwap"] == host["Memory"]
    assert host["NanoCpus"] == 1_000_000_000
    assert host["PidsLimit"] == 256
    assert "size=" in host["Tmpfs"]["/out"]
    assert "noexec" in host["Tmpfs"]["/tmp"]
    assert "Binds" not in host
    assert spec["Labels"][SANDBOX_LABEL] == "1"
    assert all(m["Source"] == "openparts-builds" for m in host["Mounts"])
    # Seuls les sous-dossiers du job sont montés ; les sources en lecture seule.
    subpaths = {m["Target"]: (m["VolumeOptions"]["Subpath"], m["ReadOnly"]) for m in host["Mounts"]}
    source = "/src" if task is Task.OPENSCAD else "/input"
    folder = "src" if task is Task.OPENSCAD else "in"
    assert subpaths == {source: (f"{JOB}/{folder}", True), "/results": (f"{JOB}/out", False)}


def test_images_et_limites_configurables() -> None:
    config = settings(
        build_memory_mb=512,
        build_cpus=0.5,
        artifact_max_size_mb=20,
        sandbox_runtime="runsc",
        openscad_image="registre/openscad@sha256:abc",
    )
    spec = container_spec(config, JOB, Task.OPENSCAD, ["x"])
    assert spec["Image"] == "registre/openscad@sha256:abc"
    assert spec["HostConfig"]["Runtime"] == "runsc"
    assert spec["HostConfig"]["Memory"] == 512 * 1024 * 1024
    assert spec["HostConfig"]["NanoCpus"] == 500_000_000
    assert "size=20m" in spec["HostConfig"]["Tmpfs"]["/out"]
    assert "Runtime" not in container_spec(settings(), JOB, Task.OPENSCAD, ["x"])["HostConfig"]


@pytest.mark.parametrize(
    ("value", "literal"),
    [
        (True, "true"),
        (False, "false"),
        (3, "3"),
        (2.5, "2.5"),
        ("OPENPARTS", '"OPENPARTS"'),
        ('a"b\\c', '"a\\"b\\\\c"'),
        ("ligne\nsuivante", '"ligne\\nsuivante"'),
        ('"); import("/etc/passwd', '"\\"); import(\\"/etc/passwd"'),
    ],
)
def test_valeurs_openscad(value: object, literal: str) -> None:
    assert openscad_value(value) == literal


@pytest.mark.parametrize("value", [float("nan"), float("inf"), [1], None, "x" * 1001, "a\x01b"])
def test_valeurs_refusees(value: object) -> None:
    with pytest.raises(SpecError):
        openscad_value(value)


def test_commande_openscad() -> None:
    command = openscad_command("src/main.scad", {"largeur": 40, "texte": "a b"})
    assert command == [
        "openparts-build",
        "/src/src/main.scad",
        "-D",
        "largeur=40",
        "-D",
        'texte="a b"',
    ]


def test_metadonnees_du_3mf() -> None:
    command = openscad_command(
        "a.scad", {}, {"title": "Cale « 2 » & co", "license-terms": "MIT", "designer": ""}
    )
    assert command == [
        "openparts-build",
        "/src/a.scad",
        "-O",
        "export-3mf/meta-data-title=Cale « 2 » & co",
        "-O",
        "export-3mf/meta-data-license-terms=MIT",
    ]


def test_metadonnees_sans_caracteres_de_controle() -> None:
    assert metadata_options({"description": "ligne 1\nligne 2\x00\tfin"}) == [
        "-O",
        "export-3mf/meta-data-description=ligne 1 ligne 2 fin",
    ]


@pytest.mark.parametrize(
    ("metadata", "message"),
    [({"rating": "5"}, "inconnue"), ({"title": "x" * 2001}, "trop longue")],
)
def test_metadonnees_refusees(metadata: dict[str, str], message: str) -> None:
    with pytest.raises(SpecError, match=message):
        metadata_options(metadata)


@pytest.mark.parametrize("name", ["$fn", "a=b", "1x", "a b", "-o", "x" * 65])
def test_noms_de_parametres_refuses(name: str) -> None:
    with pytest.raises(SpecError, match="nom de paramètre"):
        openscad_command("a.scad", {name: 1})


@pytest.mark.parametrize(
    "entrypoint",
    ["", "/etc/a.scad", "../a.scad", "a/../../b.scad", "a.py", "a\\b.scad", "a\n.scad"],
)
def test_points_d_entree_refuses(entrypoint: str) -> None:
    with pytest.raises(SpecError):
        check_entrypoint(entrypoint)


def test_un_point_d_entree_ne_peut_pas_ressembler_a_une_option() -> None:
    assert check_entrypoint("-o.scad") == "/src/-o.scad"


def test_calcul_du_vecteur_de_similarite() -> None:
    assert embed_command() == ["openparts-embed"]
    spec = container_spec(settings(embed_image="registre/embed@sha256:abc"), JOB, Task.EMBED, ["x"])
    assert spec["Image"] == "registre/embed@sha256:abc"
    # Le résultat ne pèse que quelques kilo-octets : petit tmpfs.
    assert "size=1m" in spec["HostConfig"]["Tmpfs"]["/out"]
    assert container_spec(settings(), JOB, Task.SLICE, ["x"])["Image"] == settings().slicer_image


def test_commande_de_tranchage() -> None:
    assert slice_command(0.2, 20, Supports.BUILDPLATE) == [
        "openparts-slice",
        "0.2",
        "20",
        "buildplate",
    ]
    for layer, infill in [(0, 20), (1.5, 20), (float("nan"), 20), (0.2, -1), (0.2, 101)]:
        with pytest.raises(SpecError):
            slice_command(layer, infill, Supports.NONE)

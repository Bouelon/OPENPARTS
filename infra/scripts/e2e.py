#!/usr/bin/env python3
"""Test de bout en bout : des URL de dépôt aux fichiers téléchargeables.

Pour chaque pièce d'exemple servie par ``git-examples`` :

1. ``POST /pieces`` avec l'URL du dépôt ;
2. attente de la fin de tous les jobs (indexation, builds, validations) ;
3. vérifications : tous les jobs ont réussi, chaque tag a donné une version
   construite et validée, chaque fichier se télécharge via son URL signée et
   son SHA-256 correspond.

Aucune dépendance hors bibliothèque standard. Usage : ``make e2e``.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
import urllib.request
from typing import Any

API = os.environ.get("OPENPARTS_API", "http://127.0.0.1:8000")
GIT = os.environ.get("OPENPARTS_EXAMPLES_GIT", "http://git-examples:8080/openparts")
TIMEOUT_S = float(os.environ.get("E2E_TIMEOUT", "600"))
EXAMPLES = {
    # dossier : nombre de versions attendues
    "cale-de-porte": 2,
    "crochet-mural": 1,
    "boite-parametrique": 1,
}
FINISHED = {"succeeded", "failed"}


def request(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    """Appel JSON à l'API."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(  # noqa: S310 - URL de l'API locale
        API + path, data=data, method=method, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=30) as response:  # noqa: S310
        return json.load(response)


def download(url: str) -> bytes:
    """Télécharge un fichier via son URL signée."""
    with urllib.request.urlopen(url, timeout=30) as response:  # noqa: S310
        data: bytes = response.read()
    return data


def wait_jobs(piece_id: str, expected_versions: int) -> list[dict[str, Any]]:
    """Attend que la pièce ait tous ses jobs terminés (1 index + 2 par version)."""
    expected = 1 + 2 * expected_versions
    deadline = time.monotonic() + TIMEOUT_S
    while time.monotonic() < deadline:
        jobs: list[dict[str, Any]] = request("GET", f"/pieces/{piece_id}/jobs")
        failed = [j for j in jobs if j["status"] == "failed"]
        if failed or (len(jobs) >= expected and all(j["status"] in FINISHED for j in jobs)):
            return jobs
        time.sleep(2)
    raise SystemExit(f"délai dépassé ({TIMEOUT_S:g} s) pour la pièce {piece_id}")


def check_piece(name: str, versions: int) -> list[str]:
    """Vérifie une pièce ; renvoie la liste des problèmes."""
    problems: list[str] = []
    registration = request("POST", "/pieces", {"repo_url": f"{GIT}/{name}"})
    piece_id = registration["piece"]["id"]
    jobs = wait_jobs(piece_id, versions)

    for job in jobs:
        if job["status"] != "succeeded":
            detail = request("GET", f"/jobs/{job['id']}")
            problems.append(f"{name} : job {job['kind']} en échec : {job['error']}")
            print(detail["log"][-3000:], file=sys.stderr)

    builds = [request("GET", f"/jobs/{j['id']}") for j in jobs if j["kind"] == "build"]
    validations = [request("GET", f"/jobs/{j['id']}") for j in jobs if j["kind"] == "validate"]
    if len(builds) != versions or len(validations) != versions:
        problems.append(
            f"{name} : {len(builds)} build(s) et {len(validations)} validation(s), "
            f"{versions} attendu(s)"
        )

    for build in builds:
        kinds = sorted(a["kind"] for a in build["artifacts"])
        if kinds != ["3mf", "png", "stl"]:
            problems.append(f"{name} : fichiers produits inattendus : {kinds}")
        for artifact in build["artifacts"]:
            content = download(artifact["download_url"])
            if hashlib.sha256(content).hexdigest() != artifact["sha256"]:
                problems.append(f"{name} : empreinte incorrecte pour {artifact['kind']}")

    for validation in validations:
        result = validation["result"] or {}
        mesh = result.get("mesh", {})
        slicing = result.get("slicing", {})
        if not result.get("passed"):
            problems.append(f"{name} : validation non réussie : {result.get('issues')}")
        print(
            f"  {name} : {mesh.get('size_mm')} mm, étanche={mesh.get('watertight')}, "
            f"{slicing.get('print_time')}, {slicing.get('filament_g')} g"
        )
    return problems


def main() -> int:
    """Vérifie toutes les pièces d'exemple."""
    problems: list[str] = []
    for name, versions in EXAMPLES.items():
        print(f"pièce {name}…")
        problems += check_piece(name, versions)
    if problems:
        print("\n".join(["ÉCHEC du test de bout en bout :", *problems]), file=sys.stderr)
        return 1
    print(
        "test de bout en bout réussi : les 3 pièces sont construites, validées et téléchargeables"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

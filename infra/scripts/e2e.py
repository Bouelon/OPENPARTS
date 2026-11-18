#!/usr/bin/env python3
"""Test de bout en bout : des URL de dépôt aux fichiers téléchargeables.

Pour chaque pièce d'exemple servie par ``git-examples`` :

1. ``POST /pieces`` avec l'URL du dépôt ;
2. attente de la fin de tous les jobs (indexation, builds, validations) ;
3. vérifications : tous les jobs ont réussi, chaque tag a donné une version
   construite et validée, avec sa source archivée ; chaque fichier se
   télécharge via son URL signée et son SHA-256 correspond ;
4. consultation, recherche, puis webhook (nouvelle lecture du dépôt).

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

    indexes = [request("GET", f"/jobs/{j['id']}") for j in jobs if j["kind"] == "index"]
    sources = [a for job in indexes for a in job["artifacts"] if a["kind"] == "source"]
    if len(sources) != versions:
        problems.append(f"{name} : {len(sources)} source(s) archivée(s), {versions} attendue(s)")
    for artifact in sources:
        content = download(artifact["download_url"])
        if hashlib.sha256(content).hexdigest() != artifact["sha256"] or content[:2] != b"\x1f\x8b":
            problems.append(f"{name} : archive de la source incorrecte")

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


def eventually(check: Any, timeout_s: float = 30) -> Any:
    """Réessaie ``check`` jusqu'à ce qu'il renvoie une valeur vraie (index asynchrone)."""
    deadline = time.monotonic() + timeout_s
    while True:
        value = check()
        if value or time.monotonic() > deadline:
            return value
        time.sleep(1)


def check_catalog() -> list[str]:
    """Consultation : liste, fiche, recherche avec filtres, téléchargement par /files."""
    problems: list[str] = []
    listing = request("GET", "/pieces?per_page=100")
    slugs = {item["slug"].rsplit("/", 1)[-1]: item for item in listing["items"]}
    missing = set(EXAMPLES) - set(slugs)
    if missing:
        return [f"catalogue : pièces absentes de GET /pieces : {sorted(missing)}"]

    crochet = slugs["crochet-mural"]
    if crochet["validated"] is not True or not crochet["thumbnail_url"]:
        problems.append("catalogue : le crochet devrait être validé et avoir une vignette")
    detail = request("GET", f"/pieces/{crochet['id']}")
    files = {f["kind"]: f for f in detail["latest"]["files"]}
    with urllib.request.urlopen(files["stl"]["url"], timeout=30) as response:  # noqa: S310
        content = response.read()
    if hashlib.sha256(content).hexdigest() != files["stl"]["sha256"]:
        problems.append("catalogue : STL téléchargé via /files incorrect")
    cale = request("GET", f"/pieces/{slugs['cale-de-porte']['id']}")
    if [v["tag"] for v in cale["versions"]] != ["v1.1.0", "v1.0.0"]:
        problems.append(f"catalogue : versions de la cale inattendues : {cale['versions']}")
    if cale["source"]["status"] != "available" or {v["upstream"] for v in cale["versions"]} != {
        "present"
    }:
        problems.append(f"catalogue : état du dépôt inattendu : {cale['source']}")
    if "source" not in {f["kind"] for f in cale["latest"]["files"]}:
        problems.append("catalogue : la source archivée n'est pas proposée sur la fiche")

    # Webhook : n'importe quelle forge, sans secret ; une nouvelle lecture est programmée.
    hook = cale["hook_url"].removeprefix(cale["hook_url"].split("/hooks/")[0])
    answer = request("POST", hook, {"ref": "refs/tags/v1.1.0"})
    if answer["status"] not in {"queued", "scheduled", "pending", "deferred"}:
        problems.append(f"webhook : réponse inattendue : {answer}")

    def names(query: str) -> set[str]:
        return {i["slug"].rsplit("/", 1)[-1] for i in request("GET", f"/search?{query}")["items"]}

    expectations = {
        "q=crochets": {"crochet-mural"},
        "q=couvercel": {"boite-parametrique"},
        "material=PETG": {"cale-de-porte", "crochet-mural"},
        "tag=maison&tag=rangement": {"crochet-mural"},
        "license=MIT": {"boite-parametrique"},
    }
    for query, expected in expectations.items():
        found = eventually(lambda q=query, e=expected: names(q) >= e and names(q))
        if not found or not expected <= found or (found - expected) & set(EXAMPLES):
            problems.append(
                f"recherche « {query} » : {sorted(found or [])}, attendu {sorted(expected)}"
            )
    print(f"  catalogue : {listing['total']} pièce(s), recherche et téléchargements vérifiés")
    return problems


def main() -> int:
    """Vérifie toutes les pièces d'exemple, puis la consultation."""
    problems: list[str] = []
    for name, versions in EXAMPLES.items():
        print(f"pièce {name}…")
        problems += check_piece(name, versions)
    if not problems:
        print("catalogue…")
        problems += check_catalog()
    if problems:
        print("\n".join(["ÉCHEC du test de bout en bout :", *problems]), file=sys.stderr)
        return 1
    print(
        "test de bout en bout réussi : les 3 pièces sont construites, validées, archivées, "
        "consultables, trouvables et téléchargeables ; le webhook relance une lecture"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

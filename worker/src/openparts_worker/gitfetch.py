"""Opérations git exécutées dans un sous-processus isolé (dulwich, Python pur).

Ce module est lancé par :mod:`openparts_worker.git`, jamais importé pour ses
effets. Le dépôt cloné vient d'un inconnu : le sous-processus

- n'exécute aucun hook, sous-module, filtre ni assistant de protocole
  (dulwich n'en a pas) ;
- ignore toute configuration git du système et de l'utilisateur ;
- ne peut joindre que l'adresse IP vérifiée au préalable pour l'hôte du dépôt
  (résolution DNS imposée : une redirection vers un autre hôte échoue) ;
- est borné : taille maximale d'un fichier écrit, mémoire, temps CPU,
  descripteurs ouverts.

Sortie : une ligne JSON sur la sortie standard.
"""

from __future__ import annotations

import argparse
import io
import json
import resource
import socket
import sys
from typing import Any

from dulwich import porcelain
from dulwich.config import ConfigFile
from dulwich.objects import Commit, Tag

TAG_PREFIX = b"refs/tags/"
PEELED_SUFFIX = b"^{}"


def apply_limits(max_file_bytes: int, max_memory_bytes: int, max_cpu_s: int) -> None:
    """Limites du processus (héritées par rien d'autre : dulwich ne lance aucun programme)."""
    resource.setrlimit(resource.RLIMIT_FSIZE, (max_file_bytes, max_file_bytes))
    resource.setrlimit(resource.RLIMIT_AS, (max_memory_bytes, max_memory_bytes))
    resource.setrlimit(resource.RLIMIT_CPU, (max_cpu_s, max_cpu_s))
    resource.setrlimit(resource.RLIMIT_NOFILE, (256, 256))


def pin_dns(host: str, address: str) -> None:
    """Seul ``host`` est résolu, et uniquement vers ``address``."""
    original = socket.getaddrinfo

    def getaddrinfo(
        name: str | bytes | None, port: str | int | None, *args: Any, **kwargs: Any
    ) -> list[Any]:
        requested = name.decode() if isinstance(name, bytes) else name
        if requested is None or requested.lower().rstrip(".") != host:
            raise socket.gaierror(socket.EAI_NONAME, f"hôte non autorisé : {requested}")
        return original(address, port, *args, **kwargs)

    socket.getaddrinfo = getaddrinfo  # type: ignore[assignment]  # signature simplifiée


def list_tags(url: str) -> list[dict[str, str]]:
    """Tags distants et SHA du commit pointé (tags annotés déréférencés)."""
    result = porcelain.ls_remote(url, config=ConfigFile(), quiet=True)
    refs: dict[bytes, bytes | None] = {
        bytes(ref): (bytes(sha) if sha is not None else None) for ref, sha in result.refs.items()
    }
    tags: dict[str, str] = {}
    for ref, sha in refs.items():
        if not ref.startswith(TAG_PREFIX) or ref.endswith(PEELED_SUFFIX) or sha is None:
            continue
        peeled = refs.get(ref + PEELED_SUFFIX) or sha
        tags[ref[len(TAG_PREFIX) :].decode("utf-8", "replace")] = peeled.decode()
    return [{"name": name, "sha": sha} for name, sha in sorted(tags.items())]


def clone_tag(url: str, tag: str, dest: str) -> str:
    """Clone superficiel (profondeur 1) du tag ; renvoie le SHA du commit."""
    repo = porcelain.clone(
        url,
        dest,
        depth=1,
        branch=f"refs/tags/{tag}".encode(),
        config=ConfigFile(),
        errstream=io.BytesIO(),
        checkout=True,
    )
    try:
        obj = repo[repo.head()]
        while isinstance(obj, Tag):
            obj = repo[obj.object[1]]
        if not isinstance(obj, Commit):
            raise ValueError("le tag ne désigne pas un commit")
        return obj.id.decode()
    finally:
        repo.close()


def main(argv: list[str] | None = None) -> int:
    """Point d'entrée du sous-processus."""
    parser = argparse.ArgumentParser(prog="gitfetch")
    parser.add_argument("action", choices=["ls-remote", "clone"])
    parser.add_argument("--url", required=True)
    parser.add_argument("--host", required=True)
    parser.add_argument("--address", required=True)
    parser.add_argument("--tag")
    parser.add_argument("--dest")
    parser.add_argument("--max-file-bytes", type=int, required=True)
    parser.add_argument("--max-memory-bytes", type=int, default=1024 * 1024 * 1024)
    parser.add_argument("--max-cpu-s", type=int, default=120)
    args = parser.parse_args(argv)

    apply_limits(args.max_file_bytes, args.max_memory_bytes, args.max_cpu_s)
    pin_dns(args.host, args.address)
    try:
        if args.action == "ls-remote":
            payload: dict[str, Any] = {"tags": list_tags(args.url)}
        else:
            if not args.tag or not args.dest:
                parser.error("--tag et --dest sont obligatoires pour clone")
            payload = {"commit": clone_tag(args.url, args.tag, args.dest)}
    except Exception as exc:  # noqa: BLE001 - toute erreur est rapportée au parent
        print(json.dumps({"error": type(exc).__name__, "detail": str(exc)[:500]}))
        return 1
    print(json.dumps(payload))
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Vérification de bout en bout : ``python -m openparts_worker.ping``.

Envoie un ping dans la file et attend la réponse du worker.
Code de sortie 0 si le worker a répondu, 1 sinon.
"""

from __future__ import annotations

import sys
import time
import uuid

from openparts_worker import broker, valkey

TIMEOUT_S = 30.0


def main(timeout_s: float = TIMEOUT_S) -> int:
    """Envoie un ping et attend « pong »."""
    broker.configure_broker()
    # Les acteurs se rattachent au broker courant à l'import : importer après la configuration.
    from openparts_worker.actors import ping, ping_key  # noqa: PLC0415

    token = uuid.uuid4().hex
    ping.send(token)
    deadline = time.monotonic() + timeout_s
    client = valkey.get_valkey()
    while time.monotonic() < deadline:
        if client.get(ping_key(token)) == "pong":
            print("pong reçu du worker")
            return 0
        time.sleep(0.2)
    print(f"aucune réponse du worker en {timeout_s:g} s", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

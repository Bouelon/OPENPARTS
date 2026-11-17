#!/bin/sh
# Test de fumée de la pile Docker Compose démarrée :
# /health doit répondre 200 et le worker doit répondre à un ping.
set -eu

COMPOSE="${COMPOSE:-docker compose}"
PORT="${API_PORT:-8000}"
URL="http://127.0.0.1:${PORT}/health"
TIMEOUT="${SMOKE_TIMEOUT:-120}"

echo "attente de $URL (jusqu'à ${TIMEOUT} s)…"
elapsed=0
until body="$(curl -fsS "$URL" 2>/dev/null)"; do
    elapsed=$((elapsed + 2))
    if [ "$elapsed" -ge "$TIMEOUT" ]; then
        echo "échec : /health ne répond pas 200" >&2
        curl -sS "$URL" >&2 || true
        $COMPOSE ps >&2
        exit 1
    fi
    sleep 2
done
echo "/health : $body"

echo "ping du worker…"
$COMPOSE exec -T worker python -m openparts_worker.ping
echo "test de fumée réussi"

#!/bin/sh
# Crée .env à partir de .env.example en générant les secrets.
# Ne touche jamais à un .env existant.
set -eu

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
EXAMPLE="$ROOT/.env.example"
TARGET="${1:-$ROOT/.env}"

if [ -e "$TARGET" ]; then
    echo "$TARGET existe déjà : rien à faire"
    exit 0
fi

hex() { od -An -N"$1" -tx1 /dev/urandom | tr -d ' \n'; }

umask 077
tmp="$(mktemp "${TARGET}.XXXXXX")"
trap 'rm -f "$tmp"' EXIT
while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in
        *__GENERE_HEX32__*) line="${line%%__GENERE_HEX32__*}$(hex 32)" ;;
        *__GENERE_GARAGE_KEY_ID__*) line="${line%%__GENERE_GARAGE_KEY_ID__*}GK$(hex 12)" ;;
    esac
    printf '%s\n' "$line" >> "$tmp"
done < "$EXAMPLE"
mv "$tmp" "$TARGET"
trap - EXIT
echo "$TARGET créé avec des secrets aléatoires"

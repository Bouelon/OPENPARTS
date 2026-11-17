#!/bin/sh
# Initialise Garage (nœud unique) : layout, clé S3 importée depuis
# l'environnement, bucket et droits. Idempotent : peut être relancé.
set -eu

: "${S3_ACCESS_KEY_ID:?S3_ACCESS_KEY_ID manquant}"
: "${S3_SECRET_ACCESS_KEY:?S3_SECRET_ACCESS_KEY manquant}"
: "${S3_BUCKET:?S3_BUCKET manquant}"
CAPACITY="${GARAGE_CAPACITY:-10G}"

log() { echo "garage-init : $*"; }

# Attendre que le nœud réponde (jusqu'à 60 s).
tries=0
until NODE="$(garage node id -q 2>/dev/null)" && GARAGE_RPC_HOST="$NODE" garage status >/dev/null 2>&1; do
    tries=$((tries + 1))
    if [ "$tries" -ge 60 ]; then
        log "Garage ne répond pas" >&2
        exit 1
    fi
    sleep 1
done
export GARAGE_RPC_HOST="$NODE"
NODE_ID="${NODE%@*}"

if garage layout show | grep -q "Current cluster layout version: 0"; then
    log "attribution du rôle de stockage ($CAPACITY)"
    garage layout assign -z local -c "$CAPACITY" "$NODE_ID"
    garage layout apply --version 1
else
    log "layout déjà appliqué"
fi

if garage key info "$S3_ACCESS_KEY_ID" >/dev/null 2>&1; then
    log "clé S3 déjà présente"
else
    log "import de la clé S3"
    garage key import --yes -n openparts "$S3_ACCESS_KEY_ID" "$S3_SECRET_ACCESS_KEY"
fi

if garage bucket info "$S3_BUCKET" >/dev/null 2>&1; then
    log "bucket « $S3_BUCKET » déjà présent"
else
    log "création du bucket « $S3_BUCKET »"
    garage bucket create "$S3_BUCKET"
fi

garage bucket allow --read --write "$S3_BUCKET" --key "$S3_ACCESS_KEY_ID"
log "prêt"

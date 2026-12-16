#!/usr/bin/env bash
# One-command deploy of Shtap to a server with Docker, nginx and certbot (for example an OVH VPS).
#
#   deploy/ovh/deploy.sh                       # ssh alias "ovh", https://shtap.doq.am
#   SHTAP_HOST=myserver SHTAP_DOMAIN=triage.example.org deploy/ovh/deploy.sh
#   SHTAP_SEMANTIC_BACKEND=transformer deploy/ovh/deploy.sh   # HuggingFace MiniLM (int8 ONNX) as the fallback
#
# Safe to re-run: uploads the source to /opt/shtap, rebuilds the image on the server, replaces the "shtap"
# container (data stays in the "shtap-data" volume; if the new one fails its health check, the previous image is
# started again and the script fails), installs the nginx site if missing and gets a certificate of its own if
# missing. Nothing else on the server is touched. The DNS record must already point at the server before the
# first run (certbot checks it).
set -euo pipefail

HOST="${SHTAP_HOST:-ovh}"
DOMAIN="${SHTAP_DOMAIN:-shtap.doq.am}"
PORT="${SHTAP_PORT:-8100}"
BACKEND="${SHTAP_SEMANTIC_BACKEND:-charngram}"
DIR=/opt/shtap
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"

echo "→ uploading source to $HOST:$DIR/src"
ssh "$HOST" "sudo mkdir -p $DIR/src && sudo chown -R \$(id -u):\$(id -g) $DIR"
rsync -az --delete \
  --exclude .git --exclude .venv --exclude node_modules --exclude frontend/dist \
  --exclude '*.db' --exclude '*.db-*' --exclude '.env*' --exclude __pycache__ \
  --exclude .pytest_cache --exclude .mypy_cache --exclude .ruff_cache --exclude htmlcov --exclude .coverage \
  --exclude .claude --exclude docs/screenshots \
  "$ROOT/" "$HOST:$DIR/src/"

ssh "$HOST" "DIR=$DIR DOMAIN=$DOMAIN PORT=$PORT BACKEND=$BACKEND bash -s" <<'REMOTE'
set -euo pipefail
cd "$DIR"

# The token-signing secret is generated on the server and never leaves it.
if [ ! -f shtap.env ]; then
  (umask 077 && printf 'TRIAGE_JWT_SECRET=%s\n' "$(openssl rand -hex 32)" > shtap.env)
fi

# Uvicorn takes the client address from X-Forwarded-For only when the peer is one of these, and then uses the
# rightmost entry that is not: the address nginx saw, never one the client wrote (with '*' it took the leftmost,
# client-controlled entry, which defeated the rate limit). nginx reaches the container through Docker's published
# port, so the peer is the bridge gateway (172.17.0.1 by default) or 127.0.0.1. tests/test_proxy_headers.py reads
# this line.
TRUSTED_PROXIES='127.0.0.1,172.16.0.0/12'
gateway=$(sudo docker network inspect bridge -f '{{(index .IPAM.Config 0).Gateway}}' 2>/dev/null || true)
case "$gateway" in
  172.1[6-9].*|172.2[0-9].*|172.3[01].*) ;;
  *) echo "::warning::Docker bridge gateway '$gateway' may be outside $TRUSTED_PROXIES: if so, all visitors share one rate-limit bucket" ;;
esac

# Published on localhost only, so nginx is the sole way in.
run_container() {
  sudo docker rm -f shtap >/dev/null 2>&1 || true
  sudo docker run -d --name shtap --restart unless-stopped \
    -p "127.0.0.1:$PORT:8000" -v shtap-data:/srv/data --env-file shtap.env \
    -e FORWARDED_ALLOW_IPS="$TRUSTED_PROXIES" "$1" >/dev/null
}
healthy() {
  for _ in $(seq 1 60); do
    curl -fsS "http://127.0.0.1:$PORT/health" >/dev/null 2>&1 && return 0
    sleep 1
  done
  return 1
}

# Keep what is live now as shtap:previous for a rollback. The running container's image, not shtap:latest: after a
# rolled-back deploy, shtap:latest is the image that failed.
if live=$(sudo docker container inspect -f '{{.Image}}' shtap 2>/dev/null); then
  sudo docker tag "$live" shtap:previous
fi

echo "→ building the image (first build takes a few minutes)"
sudo docker build -q --build-arg SEMANTIC_BACKEND="$BACKEND" -t shtap:latest src >/dev/null

echo "→ replacing the container"
if ! run_container shtap:latest || ! healthy; then
  echo "✗ the new container failed its health check; its last log lines:"
  sudo docker logs --tail 50 shtap || true
  if sudo docker image inspect shtap:previous >/dev/null 2>&1; then
    echo "→ rolling back to the previous image"
    run_container shtap:previous
    if healthy; then echo "✓ the previous version is live again"; else echo "✗ the previous version is not healthy either"; fi
  fi
  exit 1
fi

if [ ! -f /etc/nginx/sites-available/shtap ]; then
  echo "→ installing the nginx site for $DOMAIN"
  sed -e "s/__DOMAIN__/$DOMAIN/g" -e "s/__PORT__/$PORT/g" src/deploy/ovh/nginx-shtap.conf \
    | sudo tee /etc/nginx/sites-available/shtap >/dev/null
  sudo ln -sf /etc/nginx/sites-available/shtap /etc/nginx/sites-enabled/shtap
  sudo nginx -t
  sudo systemctl reload nginx
fi
# A certificate of its own (never one shared with other sites on the server); retried on every run until it exists.
if ! sudo test -d "/etc/letsencrypt/live/$DOMAIN"; then
  echo "→ requesting a certificate for $DOMAIN"
  sudo certbot --nginx -d "$DOMAIN" --cert-name "$DOMAIN" --non-interactive --agree-tos --redirect || {
    echo "✗ certbot failed: is the DNS record for $DOMAIN live yet? Re-run this script in a minute."; exit 1; }
fi
REMOTE

echo "→ checking https://$DOMAIN"
curl -fsS "https://$DOMAIN/health" && echo && echo "✓ live at https://$DOMAIN"

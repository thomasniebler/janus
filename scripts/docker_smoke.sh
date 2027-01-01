#!/usr/bin/env bash
# Build the container image, start it with compose on a throwaway volume, and check that a fresh
# Janus works: version, web app, native libraries, first admin and login, and that the login
# survives a new container on the same volume. Removes its containers and volume afterwards.
#
#   scripts/docker_smoke.sh [--no-build]     (JANUS_PORT picks the host port, default 18080)
set -euo pipefail

cd "$(dirname "$0")/.."
export JANUS_PORT="${JANUS_PORT:-18080}"
unset JANUS_DOMAIN COMPOSE_PROFILES
url="http://localhost:$JANUS_PORT"
# Its own project and image, and neither `.env` nor `janus.env` (which may name a live database),
# so a Janus that already runs from this checkout is not touched.
export JANUS_IMAGE=janus:smoke JANUS_ENV_FILE=/dev/null
compose() { docker compose --project-name janus-smoke --env-file /dev/null "$@"; }
finish() {
  status=$?
  if [ "$status" -ne 0 ]; then compose logs --tail 100 janus || true; fi
  compose down --volumes --timeout 5 >/dev/null 2>&1 || true
  exit "$status"
}
trap finish EXIT

compose config --quiet
if [ "${1:-}" != --no-build ]; then compose build; fi
compose up --detach --wait --no-build

version=$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml | head -n 1)
health=$(curl --fail --silent --show-error "$url/api/status/health")
grep --quiet --fixed-strings "\"version\":\"$version\"" <<<"$health" || { echo "expected $version: $health" >&2; exit 1; }
curl --fail --silent --show-error "$url/" | grep --quiet '<div id="root"' || { echo "no web app at $url/" >&2; exit 1; }
[ "$(compose exec -T janus id -u)" = 1000 ] || { echo "Janus runs as the wrong user" >&2; exit 1; }
compose exec -T janus python - < scripts/deployment_capabilities.py

login() {
  curl --fail --silent --show-error --output /dev/null "$url/api/auth/login" \
    --header "Origin: $url" --header 'Content-Type: application/json' \
    --data '{"username": "smoke", "password": "docker-smoke-password"}'
}
compose exec -T janus janus user bootstrap-admin smoke --password docker-smoke-password
login

# Settings (the secret key), database and encryption key all live on the volume.
key_before=$(compose exec -T janus sh -c 'cat /data/config/janus/settings.toml /data/share/janus/.janus_key | sha256sum')
compose up --detach --wait --no-build --force-recreate
key_after=$(compose exec -T janus sh -c 'cat /data/config/janus/settings.toml /data/share/janus/.janus_key | sha256sum')
[ "$key_before" = "$key_after" ] || { echo "the keys changed with the container" >&2; exit 1; }
login

echo "PASS  Janus $version builds, starts, creates an admin and keeps its data in a new container"

#!/usr/bin/env bash
# Runs ON THE SERVER: rebuild with fresh base images and restart. Also run weekly by cron (see cloud-init.yaml).
set -euo pipefail
cd /opt/reverse-apply/app/deploy
export COMPOSE_PROJECT_NAME=reverse-apply
# One build at a time on this small server: the other apps' deploy scripts take the same lock, so two builds never run side by side and run it out of memory.
exec 9>/var/lock/deploy.lock
flock -w 1800 9 || { echo "another deploy has held the lock for 30 minutes" >&2; exit 1; }
# Other apps share this server's Caddy: the two Docker networks it joins must exist before compose starts (the compose file names them as external),
# and /opt/caddy-sites holds their Caddy site files (mounted read-only). Both steps do nothing when everything is already there.
for n in web solo-net; do docker network inspect "$n" >/dev/null 2>&1 || docker network create "$n" >/dev/null; done
mkdir -p /opt/caddy-sites
docker compose --env-file /opt/reverse-apply/state/.env build --pull
docker compose --env-file /opt/reverse-apply/state/.env pull caddy
docker compose --env-file /opt/reverse-apply/state/.env up -d
# A deploy replaces the app folder, but a running Caddy keeps the old Caddyfile (a mounted file stays the one it was at start), and "up -d" does not
# notice. Restart Caddy when the two differ; the other apps' sites are away for a second or two.
if ! docker compose --env-file /opt/reverse-apply/state/.env exec -T caddy cat /etc/caddy/Caddyfile </dev/null | cmp -s - Caddyfile; then
  echo "Caddyfile changed: restarting Caddy"
  docker compose --env-file /opt/reverse-apply/state/.env restart caddy
fi
docker image prune -f >/dev/null

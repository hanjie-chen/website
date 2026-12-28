#!/usr/bin/env bash
set -euo pipefail

DEPLOY_SHA="${1:-}"

if [[ -z "${DEPLOY_SHA}" ]]; then
  echo "Usage: $0 <deploy_sha>" >&2
  exit 2
fi

echo "[deploy] Using image tag: ${DEPLOY_SHA}"

export WEB_APP_IMAGE_TAG="${DEPLOY_SHA}"
export ARTICLES_SYNC_IMAGE_TAG="${DEPLOY_SHA}"

running_image_ref() {
  local service="$1"
  local container_id

  container_id="$(docker compose ps -q "${service}" 2>/dev/null || true)"
  if [[ -z "${container_id}" ]]; then
    return 0
  fi

  docker inspect "${container_id}" --format '{{.Config.Image}}'
}

nginx_container_id() {
  docker compose ps -q nginx-modsecurity 2>/dev/null || true
}

previous_nginx_container="$(nginx_container_id)"
previous_nginx_image="$(running_image_ref nginx-modsecurity)"
previous_dozzle_image="$(running_image_ref dozzle)"

rollback_service() {
  local service="$1"
  local image_ref="$2"

  if [[ -z "${image_ref}" ]]; then
    echo "[rollback] No previous image recorded for ${service}; skipping." >&2
    return 0
  fi

  if [[ ! "${image_ref}" =~ ^[a-zA-Z0-9._/@:-]+$ ]]; then
    echo "[rollback] Refusing unsafe image reference for ${service}." >&2
    return 1
  fi

  echo "[rollback] Restoring ${service} to ${image_ref}..." >&2
  printf '{"services":{"%s":{"image":"%s"}}}\n' "${service}" "${image_ref}" \
    | docker compose -f compose.yml -f - up -d --no-deps "${service}"
}

rollback_third_party() {
  local rollback_status=0

  echo "[rollback] Restoring previous third-party container images..." >&2
  rollback_service dozzle "${previous_dozzle_image}" || rollback_status=1
  rollback_service nginx-modsecurity "${previous_nginx_image}" || rollback_status=1

  docker compose exec -T nginx-modsecurity nginx -s reload >/dev/null 2>&1 || true
  ./scripts/deploy/wait_services_healthy.sh nginx-modsecurity dozzle || rollback_status=1
  ./scripts/deploy/smoke_check.sh || rollback_status=1

  return "${rollback_status}"
}

fail_after_apply() {
  local reason="$1"

  echo "[deploy] ${reason}" >&2
  if ! rollback_third_party; then
    echo "[rollback] Automatic third-party rollback also failed." >&2
  fi
  exit 1
}

# Pull every production image explicitly. First-party services resolve to the
# deploy SHA; third-party services resolve to immutable digests from compose.yml.
if ! docker compose pull --policy always web-app articles-sync nginx-modsecurity dozzle; then
  echo "[deploy] Image pull failed before applying Compose changes." >&2
  exit 1
fi

# A release can change how notes render or are stored. Build them with the new image
# while the running site still serves its own, so a failure leaves it untouched and
# readers never meet an empty list.
echo "[deploy] Building notes for the new release..."
if ! docker compose run --rm --no-deps -T web-app flask build-notes --if-changed; then
  echo "[deploy] Notes failed to build; the running site was not changed." >&2
  exit 1
fi

# Apply compose changes for all services.
if ! docker compose up -d --remove-orphans; then
  fail_after_apply "Compose apply failed."
fi

# Succeed when nginx still runs with the config files of an earlier checkout.
# Compose does not notice edits to mounted files, and git replaces them, so the
# container keeps the old ones until it is recreated.
nginx_config_changed() {
  local file

  for file in \
    conf.d/default.conf:/etc/nginx/templates/conf.d/default.conf.template \
    REQUEST-900-EXCLUSION-RULES-BEFORE-CRS.conf:/etc/modsecurity.d/owasp-crs/rules/REQUEST-900-EXCLUSION-RULES-BEFORE-CRS.conf; do
    if ! docker compose exec -T nginx-modsecurity cat "${file#*:}" \
      | cmp -s - "nginx-modsecurity/${file%%:*}"; then
      return 0
    fi
  done
  return 1
}

if [[ "$(nginx_container_id)" != "${previous_nginx_container}" ]]; then
  # Compose has just replaced it, after web-app, so it starts with the current
  # configuration and addresses. A reload would come before nginx is up, fail,
  # and end in a needless restart that interrupts the site.
  echo "[deploy] nginx-modsecurity is new; no reload needed."
elif nginx_config_changed; then
  echo "[deploy] Recreating nginx-modsecurity with its new configuration..."
  if ! docker compose up -d --no-deps --force-recreate nginx-modsecurity; then
    fail_after_apply "Nginx recreation failed."
  fi
else
  # nginx can keep stale upstream target after web-app container recreation.
  # Reload nginx so upstream DNS/cache state is refreshed to current container IPs.
  # Send the reload signal inside the container: Docker's kill API marks even HUP
  # as a manual stop, preventing an unless-stopped container from starting at boot.
  echo "[deploy] Reloading nginx-modsecurity..."
  if ! docker compose exec -T nginx-modsecurity nginx -s reload \
    && ! docker compose restart nginx-modsecurity; then
    fail_after_apply "Nginx reload/restart failed."
  fi
fi

if ! ./scripts/deploy/wait_services_healthy.sh web-app; then
  fail_after_apply "Web app health validation failed."
fi

# Pick up what was pushed to the knowledge base since its last sync. When this fails
# the site still serves the build made above: finish the checks, then report it
# without rolling back.
notes_current=1
echo "[deploy] Syncing notes..."
if ! docker compose exec -T -e REQUIRE_REINDEX=1 articles-sync \
  su-exec appuser /usr/local/bin/update-articles.sh; then
  notes_current=0
fi

if ! ./scripts/deploy/wait_services_healthy.sh web-app nginx-modsecurity dozzle; then
  fail_after_apply "Service health validation failed."
fi

if ! ./scripts/deploy/smoke_check.sh; then
  fail_after_apply "Smoke validation failed."
fi

if ! ./scripts/deploy/verify_image_refs.sh nginx-modsecurity dozzle; then
  fail_after_apply "Running third-party image references do not match compose.yml."
fi

if [[ "${notes_current}" != "1" ]]; then
  echo "[deploy] Services are up, but the notes are still those of the last build." >&2
  exit 1
fi

docker compose ps

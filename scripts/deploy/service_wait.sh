#!/usr/bin/env bash
# Shared waiting helpers for deploy scripts.
# This file is sourced by other scripts (it is not executed directly).

wait_for_healthy() {
  # Args:
  #   1) service name (compose container name)
  #   2) timeout seconds
  #   3) poll interval seconds
  #   4) log prefix
  local service="$1"
  local timeout_seconds="$2"
  local interval_seconds="$3"
  local log_prefix="$4"
  local inspect_format='{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}'

  # Poll until healthy, timeout, or fatal state.
  local elapsed=0
  while true; do
    local status
    status="$(docker inspect --format "${inspect_format}" "${service}" 2>/dev/null || true)"

    if [[ "${status}" == "healthy" ]]; then
      echo "[${log_prefix}] ${service} is healthy."
      return 0
    fi

    if [[ "${status}" == "exited" || "${status}" == "dead" ]]; then
      echo "[${log_prefix}] ${service} is not running (${status})." >&2
      docker compose logs --tail=80 "${service}" || true
      return 1
    fi

    if (( elapsed >= timeout_seconds )); then
      echo "[${log_prefix}] Timeout waiting ${service} healthy (status=${status:-unknown}, waited=${elapsed}s)." >&2
      docker compose logs --tail=80 "${service}" || true
      return 1
    fi

    sleep "${interval_seconds}"
    elapsed=$((elapsed + interval_seconds))
  done
}

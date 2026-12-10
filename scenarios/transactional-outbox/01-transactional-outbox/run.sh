#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "$0")"
compose() {
    docker compose -p lab-scenario-transactional-outbox -f compose.yaml "$@"
}

client() {
    compose exec -T php php experiment.php "$@" </dev/null
}

case "${1:-}" in
    up)
        compose up -d --build </dev/null
        for ((attempt = 1; attempt <= 60; attempt++)); do
            if output=$(client probe 2>&1); then
                printf '%s\n' "$output"
                exit 0
            fi
            sleep 1
        done
        printf '%s\n' "$output" >&2
        exit 1
        ;;
    seed|run|reset)
        client "$1"
        ;;
    down)
        compose down --volumes </dev/null
        ;;
    *)
        printf '用法 %s {up|seed|run|reset|down}\n' "$0" >&2
        exit 2
        ;;
esac

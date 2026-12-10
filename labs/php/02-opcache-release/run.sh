#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")"

compose() {
    docker compose -p lab-php -f compose.yaml "$@"
}

case "${1:-}" in
    up)
        compose up -d
        for group in unchecked checked; do
            attempts=0
            until curl --noproxy '*' --max-time 1 -fsS "http://127.0.0.1:13701/$group/probe?action=inspect" >/dev/null 2>&1; do
                attempts=$((attempts + 1))
                if [ "$attempts" -ge 20 ]; then
                    compose logs --tail 30 >&2
                    exit 1
                fi
                sleep 1
            done
        done
        compose exec -T unchecked php /lab/experiment.php ready </dev/null
        ;;
    seed|run|reset)
        compose exec -T unchecked php /lab/experiment.php "$1" </dev/null
        ;;
    down)
        compose down --volumes
        ;;
    *)
        echo '用法 ./run.sh up|seed|run|reset|down' >&2
        exit 2
        ;;
esac

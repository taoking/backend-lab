#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")"

compose() {
    docker compose -p lab-php -f compose.yaml "$@"
}

case "${1:-}" in
    up)
        compose up -d
        attempts=0
        until curl --noproxy '*' --max-time 1 -fsS 'http://127.0.0.1:13700/two/work?id=ready' >/dev/null 2>&1; do
            attempts=$((attempts + 1))
            if [ "$attempts" -ge 20 ]; then
                compose logs --tail 30 fpm nginx >&2
                exit 1
            fi
            sleep 1
        done
        compose exec -T fpm php /lab/experiment.php ready
        ;;
    seed|run|reset)
        compose exec -T fpm php /lab/experiment.php "$1"
        ;;
    down)
        compose down --volumes
        ;;
    *)
        echo '用法：./run.sh up|seed|run|reset|down' >&2
        exit 2
        ;;
esac

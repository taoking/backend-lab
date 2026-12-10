#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")"

compose() {
    docker compose -p lab-php -f compose.yaml "$@"
}

lab_php() {
    compose exec -T cli php -d memory_limit=128M -d zend.enable_gc=1 -d opcache.enable_cli=0 \
        /lab/experiment.php "$@" </dev/null
}

case "${1:-}" in
    up)
        compose up -d
        lab_php ready
        ;;
    seed|reset)
        lab_php "$1"
        ;;
    run)
        lab_php acyclic
        lab_php cyclic
        ;;
    down)
        compose down --volumes
        ;;
    *)
        echo '用法 ./run.sh up|seed|run|reset|down' >&2
        exit 2
        ;;
esac

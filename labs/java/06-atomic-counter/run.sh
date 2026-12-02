#!/bin/sh
set -eu

cd "$(dirname "$0")"
state=.lab-data
classes="$state/classes"
seed="$state/workload.txt"
main_class=AtomicCounterLab
java_dir=
if [ -n "${JAVA_HOME:-}" ]; then
    java_dir="$JAVA_HOME/bin/"
fi

unset JAVA_TOOL_OPTIONS JDK_JAVA_OPTIONS _JAVA_OPTIONS JDK_JAVAC_OPTIONS

launch() {
    "${java_dir}java" -Xms128m -Xmx128m -XX:+UseG1GC -cp "$classes" "$main_class" "$@"
}

case "${1:-}" in
    up)
        mkdir -p "$classes"
        "${java_dir}javac" --release 21 -Xlint:all -Werror -d "$classes" "$main_class.java"
        launch --check
        ;;
    seed)
        if [ ! -f "$classes/$main_class.class" ]; then
            printf '请先运行 up。\n' >&2
            exit 2
        fi
        printf '%s\n' '4 100000' > "$seed"
        printf 'seed workers=4 updates_per_worker=100000 path=%s\n' "$seed"
        ;;
    run)
        if [ ! -f "$seed" ]; then
            printf '请先运行 seed。\n' >&2
            exit 2
        fi
        status=0
        launch volatile "$seed" || status=1
        launch atomic "$seed" || status=1
        exit "$status"
        ;;
    reset)
        rm -f "$seed"
        printf 'reset seed=%s removed\n' "$seed"
        ;;
    down)
        rm -rf "$state"
        printf 'down state=%s removed\n' "$state"
        ;;
    *)
        printf '用法：%s {up|seed|run|reset|down}\n' "$0" >&2
        exit 2
        ;;
esac

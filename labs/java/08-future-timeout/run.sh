#!/bin/sh
set -eu

cd "$(dirname "$0")"
state=.lab-data
classes="$state/classes"
seed="$state/inputs.txt"
main_class=FutureTimeoutLab
java_dir=
if [ -n "${JAVA_HOME:-}" ]; then
    java_dir="$JAVA_HOME/bin/"
fi

unset JAVA_TOOL_OPTIONS JDK_JAVA_OPTIONS _JAVA_OPTIONS JDK_JAVAC_OPTIONS

launch() {
    timeout -k 2s 30s "${java_dir}java" -Xms128m -Xmx128m -XX:+UseG1GC -cp "$classes" "$main_class" "$@"
}

case "${1:-}" in
    up)
        mkdir -p "$classes"
        timeout -k 2s 30s "${java_dir}javac" --release 21 -Xlint:all -Werror -d "$classes" "$main_class.java"
        launch --check
        ;;
    seed)
        if [ ! -f "$classes/$main_class.class" ]; then
            printf '请先运行 up。\n' >&2
            exit 2
        fi
        printf '%s\n' 'request-A-001' 'request-B-001' > "$seed"
        printf 'seed input_a=request-A-001 input_b=request-B-001 path=%s\n' "$seed"
        ;;
    run)
        if [ ! -s "$seed" ]; then
            printf '请先运行 seed。\n' >&2
            exit 2
        fi
        status=0
        launch baseline "$seed" || status=1
        launch timeout "$seed" || status=1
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

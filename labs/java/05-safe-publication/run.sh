#!/bin/sh
set -eu

cd "$(dirname "$0")"
state=.lab-data
seed="$state/batches.txt"
main_class=SafePublicationLab
java_dir=
if [ -n "${JAVA_HOME:-}" ]; then
    java_dir="$JAVA_HOME/bin/"
fi

# 两组以及就绪探针使用相同的 JVM 选项。
unset JAVA_TOOL_OPTIONS JDK_JAVA_OPTIONS _JAVA_OPTIONS JDK_JAVAC_OPTIONS

launch() {
    "${java_dir}java" -Xms128m -Xmx128m -XX:+UseG1GC -cp "$state/classes" "$main_class" "$@"
}

case "${1:-}" in
    up)
        mkdir -p "$state/classes"
        "${java_dir}javac" --release 21 -Xlint:all -Werror -d "$state/classes" "$main_class.java"
        launch --check
        ;;
    seed)
        if [ ! -f "$state/classes/$main_class.class" ]; then
            printf '请先运行 up。\n' >&2
            exit 2
        fi
        printf '%s\n' 8192 > "$seed"
        printf 'seed batches=%s path=%s\n' "$(cat "$seed")" "$seed"
        ;;
    run)
        if [ ! -f "$seed" ]; then
            printf '请先运行 seed。\n' >&2
            exit 2
        fi
        status=0
        launch plain "$seed" || status=1
        launch volatile "$seed" || status=1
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

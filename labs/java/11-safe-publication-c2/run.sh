#!/bin/sh
set -eu
cd "$(dirname "$0")"
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
export JAVA_HOME="${JAVA_HOME:-$(/usr/libexec/java_home -v 21.0.10)}"
export PATH="$JAVA_HOME/bin:$PATH"
unset JAVA_TOOL_OPTIONS JDK_JAVA_OPTIONS _JAVA_OPTIONS
exec python3 runner.py "$@"

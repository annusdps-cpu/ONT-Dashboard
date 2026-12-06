#!/bin/sh
set -eu

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SDK="${ANDROID_HOME:-$HOME/android-sdk}"
ANDROID_JAR="$SDK/platforms/android-34/android.jar"

if [ ! -d "$ROOT/build/classes" ]; then
    echo "Build the app first with sh build.sh" >&2
    exit 1
fi
if [ ! -f "$ANDROID_JAR" ]; then
    echo "android.jar not found at $ANDROID_JAR" >&2
    exit 1
fi

javac -source 17 -target 17 \
    -classpath "$ANDROID_JAR:$ROOT/build/classes" \
    -d "$ROOT/build/classes" \
    "$ROOT/tools/JavaHttpCheck.java"

python3 "$ROOT/tools/mock_router.py"

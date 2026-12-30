#!/usr/bin/env bash
# Optional reproducible build on Linux, JDK 21, Android SDK 35, build-tools 35.0.0.
# The phone only needs app_process and the checked-in output.
set -eu
cd -- "$(dirname -- "$0")"
sdk=${ANDROID_HOME:-${ANDROID_SDK_ROOT:-}}
jar=${ANDROID_JAR:-$sdk/platforms/android-35/android.jar}
d8=${D8:-$sdk/build-tools/35.0.0/d8}
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
java -m jdk.compiler/com.sun.tools.javac.Main -source 8 -target 8 -g:none -bootclasspath "$jar" -d "$tmp" AuroraTraffic.java
"$d8" --release --min-api 24 --lib "$jar" --output "$tmp" "$tmp/AuroraTraffic.class"
base64 "$tmp/classes.dex"

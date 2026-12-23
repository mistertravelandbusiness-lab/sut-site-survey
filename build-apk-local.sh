#!/bin/bash
# ============================================================================
# SUT Survey — construction des APK release (utilisateur + administration)
# Prérequis : JDK 21, Gradle 8.7, Android SDK (platform 35 + build-tools 35)
# ============================================================================
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
export JAVA_HOME="${JAVA_HOME:-/home/user/tools/jdk-21}"
export ANDROID_HOME="${ANDROID_HOME:-/home/user/tools/android-sdk}"
export ANDROID_SDK_ROOT="$ANDROID_HOME"
GRADLE="${GRADLE:-/home/user/tools/gradle-8.7/bin/gradle}"

export KEYSTORE_PATH="${KEYSTORE_PATH:-$HERE/android/keystore/release.jks}"
export KEYSTORE_PASSWORD="${KEYSTORE_PASSWORD:-sutsurvey2026}"
export KEY_ALIAS="${KEY_ALIAS:-sut}"
export KEY_PASSWORD="${KEY_PASSWORD:-sutsurvey2026}"

echo "==> 1/3  Copie des applications web dans les assets"
bash "$HERE/android/prepare_assets.sh"

echo "==> 2/3  Compilation Gradle (:app :admin)"
"$GRADLE" --project-dir "$HERE/android" --no-daemon \
    :app:assembleRelease :admin:assembleRelease

echo "==> 3/3  Copie des APK dans dist/"
mkdir -p "$HERE/dist"
cp -f "$HERE/android/app/build/outputs/apk/release/app-release.apk"   "$HERE/dist/SUT-Survey-Rapports-v1.3.apk"
cp -f "$HERE/android/admin/build/outputs/apk/release/admin-release.apk" "$HERE/dist/SUT-Survey-Admin-v1.3.apk"
ls -lh "$HERE/dist"
echo "Terminé."

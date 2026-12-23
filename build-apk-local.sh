#!/usr/bin/env bash
# =====================================================================
# Build local des 2 APK de release avec la clé privée SUT.
#   Prérequis : JDK 17 + Gradle 8.7 dans le PATH, keystore de release.
#   Keystore : android/keystore/sut-release.p12 (ou KEYSTORE_PATH)
#   Secrets    : KEYSTORE_PASSWORD, KEY_ALIAS, KEY_PASSWORD (variables d'env)
#   La même clé est utilisée par la CI (secret GitHub SUT_KEYSTORE_B64).
# =====================================================================
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"

export KEYSTORE_PATH="${KEYSTORE_PATH:-$HERE/android/keystore/sut-release.p12}"
if [ ! -f "$KEYSTORE_PATH" ]; then
  echo "Keystore de release introuvable : $KEYSTORE_PATH"
  echo "Téléchargez-le depuis le dépôt privé sut-site-survey-android/release-signing/"
  echo "puis exportez KEYSTORE_PASSWORD / KEY_ALIAS / KEY_PASSWORD."
  exit 1
fi
: "${KEYSTORE_PASSWORD:?KEYSTORE_PASSWORD manquant}"
: "${KEY_ALIAS:?KEY_ALIAS manquant}"
export KEY_PASSWORD="${KEY_PASSWORD:-$KEYSTORE_PASSWORD}"

echo "==> 1/3  Copie des applications web dans les assets"
bash "$HERE/android/prepare_assets.sh"

echo "==> 2/3  Compilation Gradle (:user :admin)"
gradle --project-dir "$HERE/android" --no-daemon \
    :user:assembleRelease :admin:assembleRelease

echo "==> 3/3  APK"
ls -la "$HERE/android/user/build/outputs/apk/release/" "$HERE/android/admin/build/outputs/apk/release/"

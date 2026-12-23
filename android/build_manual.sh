#!/bin/bash
# ============================================================================
# SUT Survey — construction des APK release SANS Gradle
# (aapt2 + ECJ + d8 + zipalign + apksigner). Utile quand le téléchargement de
# la distribution Gradle est bloqué : mêmes entrées, mêmes sorties que Gradle.
# ============================================================================
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SDK="${ANDROID_HOME:-/home/user/tools/android-sdk}"
BT="$SDK/build-tools/35.0.0"
AJ="$SDK/platforms/android-35/android.jar"
JDK="${JAVA_HOME:-/home/user/.local/lib/python3.11/site-packages/jdk4py/java-runtime}"
JAVA="$JDK/bin/java"
KEYTOOL="$JDK/bin/keytool"
ECJ="/home/user/tools/ecj/ecj.jar"

KS="${KEYSTORE_PATH:-$ROOT/android/keystore/sut-release.p12}"
[ -f "$KS" ] || [ -z "${KEYSTORE_PATH:-}" ] || true
if [ ! -f "$KS" ]; then
  echo "Keystore de release introuvable : $KS"
  echo "Voir android/keystore/README.txt (sauvegarde dans le dépôt privé sut-site-survey-android)."
  exit 1
fi
KS_PASS="${KEYSTORE_PASSWORD:?KEYSTORE_PASSWORD manquant}"
KS_ALIAS="${KEY_ALIAS:?KEY_ALIAS manquant}"
KEY_PASS="${KEY_PASSWORD:-$KS_PASS}"
KS_TYPE="PKCS12"; case "$KS" in *.jks) KS_TYPE="JKS";; esac

export JAVA_HOME="$JDK"
export PATH="$JDK/bin:$PATH"

for f in "$BT/aapt2" "$AJ" "$ECJ" "$JAVA"; do
  [ -e "$f" ] || { echo "MANQUANT : $f"; exit 1; }
done

# --- keystore de signature : la clé de release existante est obligatoire (aucune création auto) ---

build_module () {           # $1 = module (user|admin)  $2 = nom APK de sortie
  local M="$1" NAME="$2"
  local DIR="$ROOT/android/$M"
  local WORK="$DIR/build/manual"
  rm -rf "$WORK"; mkdir -p "$WORK/gen" "$WORK/classes" "$WORK/dex"

  echo "── $M : ressources (aapt2 compile/link)"
  # aapt2 exige l'attribut package (AGP l'injecte via le namespace Gradle)
  local PKG
  PKG=$(grep -oE "applicationId '[^']+'" "$DIR/build.gradle" | head -1 | sed "s/applicationId //;s/'//g")
  sed "0,/<manifest /s|<manifest |<manifest package=\"$PKG\" |" \
      "$DIR/src/main/AndroidManifest.xml" > "$WORK/AndroidManifest.xml"
  "$BT/aapt2" compile --dir "$DIR/src/main/res" -o "$WORK/res.zip"
  "$BT/aapt2" link -o "$WORK/base.apk" \
      -I "$AJ" \
      --manifest "$WORK/AndroidManifest.xml" \
      -A "$DIR/src/main/assets" \
      --java "$WORK/gen" \
      --min-sdk-version 24 --target-sdk-version 35 \
      --version-code 1 --version-name 1.0 \
      --auto-add-overlay \
      "$WORK/res.zip"

  echo "── $M : compilation Java (ECJ)"
  local SRCS
  SRCS=$(find "$DIR/src/main/java" -name '*.java'; find "$WORK/gen" -name '*.java')
  # shellcheck disable=SC2086
  "$JAVA" -jar "$ECJ" -nowarn -proc:none -source 1.8 -target 1.8 \
      -cp "$AJ" -d "$WORK/classes" $SRCS 2>&1 | grep -v "^$" | head -20 || true
  [ -f "$WORK/classes/org/sut/survey/MainActivity.class" ] || \
  [ -n "$(find "$WORK/classes" -name 'MainActivity.class')" ] || { echo "ÉCHEC compilation Java ($M)"; exit 1; }

  echo "── $M : dex (d8)"
  "$JAVA" -cp "$BT/lib/d8.jar" com.android.tools.r8.D8 --release \
      --lib "$AJ" --min-api 24 --output "$WORK/dex" \
      $(find "$WORK/classes" -name '*.class')

  echo "── $M : assemblage + alignement + signature"
  cp "$WORK/base.apk" "$WORK/unsigned.apk"
  (cd "$WORK/dex" && zip -q -u -j "$WORK/unsigned.apk" classes.dex)
  "$BT/zipalign" -f -p 4 "$WORK/unsigned.apk" "$WORK/aligned.apk"
  "$BT/apksigner" sign \
      --ks "$KS" --ks-type "$KS_TYPE" --ks-pass "pass:$KS_PASS" --key-pass "pass:$KEY_PASS" --ks-key-alias "$KS_ALIAS" \
      --v1-signing-enabled true --v2-signing-enabled true \
      --out "$WORK/$NAME" "$WORK/aligned.apk"
  "$BT/apksigner" verify --print-certs "$WORK/$NAME" | head -3

  echo "── $M : APK prêt : $WORK/$NAME ($(du -h "$WORK/$NAME" | cut -f1))"
  "$BT/aapt2" dump badging "$WORK/$NAME" | grep -E "^package:|^application-label:|^launchable-activity:" || true
}

mkdir -p "$ROOT/dist"
build_module user  SUT-Survey-Rapports-v1.0.apk
build_module admin SUT-Survey-Admin-v1.0.apk

cp -f "$ROOT/android/user/build/manual/SUT-Survey-Rapports-v1.0.apk" "$ROOT/dist/"
cp -f "$ROOT/android/admin/build/manual/SUT-Survey-Admin-v1.0.apk"   "$ROOT/dist/"
( cd "$ROOT/dist" && sha256sum *.apk | tee CHECKSUMS.sha256 )
ls -lh "$ROOT/dist"

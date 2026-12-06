#!/bin/sh
set -eu

ROOT="$(cd "$(dirname "$0")" && pwd)"
SDK="${ANDROID_HOME:-$HOME/android-sdk}"
ANDROID_JAR="$SDK/platforms/android-34/android.jar"
VERSION="4.0.0"
ROUTER_URL="${ROUTER_URL:-http://192.168.100.1}"

# Signing material is deliberately not stored in this repository.
# Export these before running the script:
#   export ONT_KEYSTORE_PASS='...'
#   export ONT_KEY_PASS='...'
KEYSTORE="${ONT_KEYSTORE:-$ROOT/ont-dashboard.jks}"
KEY_ALIAS="${ONT_KEY_ALIAS:-ont}"
: "${ONT_KEYSTORE_PASS:?Set ONT_KEYSTORE_PASS before building}"
: "${ONT_KEY_PASS:?Set ONT_KEY_PASS before building}"

if [ ! -f "$ANDROID_JAR" ]; then
    echo "android.jar not found at $ANDROID_JAR" >&2
    echo "Download the Android 34 platform or set ANDROID_HOME." >&2
    exit 1
fi
if [ ! -f "$KEYSTORE" ]; then
    echo "Signing key not found at $KEYSTORE" >&2
    echo "Restore your private ont-dashboard.jks or set ONT_KEYSTORE." >&2
    exit 1
fi

APP="$ROOT/app/src/main"
BUILD="$ROOT/build"
rm -rf "$BUILD"
rm -rf "$APP/assets"
mkdir -p "$BUILD/classes" "$BUILD/dex" "$APP/assets"

# The Flask template uses absolute /static/ URLs and Jinja placeholders. The
# Android copy is a static file:// page, so rewrite those paths and values.
sed \
    -e 's|/static/|./|g' \
    -e "s|{{ router_url }}|$ROUTER_URL|g" \
    -e "s|{{ app_version }}|$VERSION|g" \
    "$ROOT/../app/templates/index.html" > "$APP/assets/index.html"
cp "$ROOT/../app/static/style.css" "$APP/assets/style.css"
cp "$ROOT/../app/static/app.js" "$APP/assets/app.js"
cp "$ROOT/../app/static/theme-init.js" "$APP/assets/theme-init.js"
cp "$ROOT/../app/static/logo.png" "$APP/assets/logo.png"
cp "$ROOT/../app/static/favicon.png" "$APP/assets/favicon.png"
cp "$ROOT/../app/static/apple-touch-icon.png" "$APP/assets/apple-touch-icon.png"
cp "$ROOT/../app/static/favicon.svg" "$APP/assets/favicon.svg"

echo "Compiling resources..."
mkdir -p "$BUILD/gen"
aapt2 compile --dir "$APP/res" -o "$BUILD/res.zip"
aapt2 link \
    -o "$BUILD/app-unsigned.apk" \
    -I "$ANDROID_JAR" \
    --manifest "$APP/AndroidManifest.xml" \
    -R "$BUILD/res.zip" \
    -A "$APP/assets" \
    --java "$BUILD/gen" \
    --auto-add-overlay

echo "Compiling Java..."
{
    find "$APP/java" -name '*.java'
    find "$BUILD/gen" -name '*.java'
} > "$BUILD/sources.txt"
javac -source 17 -target 17 \
    -classpath "$ANDROID_JAR" \
    -d "$BUILD/classes" \
    @"$BUILD/sources.txt"

echo "Building DEX..."
jar cf "$BUILD/classes.jar" -C "$BUILD/classes" .
d8 --lib "$ANDROID_JAR" --min-api 24 --output "$BUILD/dex" "$BUILD/classes.jar"
cd "$BUILD/dex"
zip -q -j "$BUILD/app-unsigned.apk" classes.dex
cd "$ROOT"

echo "Signing..."
apksigner sign \
    --ks "$KEYSTORE" \
    --ks-key-alias "$KEY_ALIAS" \
    --ks-pass env:ONT_KEYSTORE_PASS \
    --key-pass env:ONT_KEY_PASS \
    --out "$BUILD/ONT-Dashboard-$VERSION.apk" \
    "$BUILD/app-unsigned.apk"

apksigner verify --print-certs "$BUILD/ONT-Dashboard-$VERSION.apk"
aapt2 dump badging "$BUILD/ONT-Dashboard-$VERSION.apk" | sed -n '1,3p'

DOWNLOAD="/storage/emulated/0/Download"
RELEASE_DIR="${RELEASE_DIR:-$DOWNLOAD/ONT-Dashboard/release-assets}"
if [ -d "$DOWNLOAD" ]; then
    mkdir -p "$RELEASE_DIR"
    cp -f "$BUILD/ONT-Dashboard-$VERSION.apk" "$RELEASE_DIR/ONT-Dashboard-$VERSION.apk"
    echo "Copied to $RELEASE_DIR/ONT-Dashboard-$VERSION.apk"
fi

echo
echo "APK: $BUILD/ONT-Dashboard-$VERSION.apk"
sha256sum "$BUILD/ONT-Dashboard-$VERSION.apk"

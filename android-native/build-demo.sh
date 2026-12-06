#!/bin/sh
set -eu

ROOT="$(cd "$(dirname "$0")" && pwd)"
SDK="${ANDROID_HOME:-$HOME/android-sdk}"
ANDROID_JAR="$SDK/platforms/android-34/android.jar"
VERSION="4.0.0-demo"
APK_NAME="ONT-Dashboard-4.0.0-DEMO"
ROUTER_URL="DEMO - no router connection"

# Signing material is deliberately not stored in this repository.
KEYSTORE="${ONT_KEYSTORE:-$ROOT/ont-dashboard.jks}"
KEY_ALIAS="${ONT_KEY_ALIAS:-ont}"
: "${ONT_KEYSTORE_PASS:?Set ONT_KEYSTORE_PASS before building}"
: "${ONT_KEY_PASS:?Set ONT_KEY_PASS before building}"

if [ ! -f "$ANDROID_JAR" ]; then
    echo "android.jar not found at $ANDROID_JAR" >&2
    echo "Download the Android 34 platform or set ANDROID_HOME." >&2
    exit 1
fi

APP="$ROOT/app/src/main"
DEMO="$ROOT/app/src/demo"
SNAPSHOT="$ROOT/demo-snapshot-4.0.0"
BUILD="$ROOT/build-demo"
ASSETS="$BUILD/assets"

if [ ! -f "$SNAPSHOT/index.html" ] || [ ! -f "$SNAPSHOT/app.js" ] || [ ! -f "$SNAPSHOT/style.css" ]; then
    echo "Frozen demo snapshot is missing from $SNAPSHOT" >&2
    exit 1
fi
if [ ! -f "$KEYSTORE" ]; then
    echo "Signing key not found at $KEYSTORE" >&2
    echo "Restore your private ont-dashboard.jks or set ONT_KEYSTORE." >&2
    exit 1
fi

rm -rf "$BUILD"
mkdir -p "$BUILD/classes" "$BUILD/dex" "$ASSETS"

echo "Generating demo assets and icons from the frozen 4.0.0 snapshot..."
python3 "$ROOT/tools/make_demo_icon.py"
cp "$SNAPSHOT/style.css" "$ASSETS/style.css"
cp "$SNAPSHOT/theme-init.js" "$ASSETS/theme-init.js"
cp "$SNAPSHOT/logo.png" "$ASSETS/logo.png"
cp "$SNAPSHOT/favicon.png" "$ASSETS/favicon.png"
cp "$SNAPSHOT/apple-touch-icon.png" "$ASSETS/apple-touch-icon.png"
cp "$SNAPSHOT/favicon.svg" "$ASSETS/favicon.svg"
cp "$DEMO/assets/demo.css" "$ASSETS/demo.css"
sed \
    -e 's/ · ONT Dashboard/ · DEMO ONT Dashboard/g' \
    -e 's/"Connect to router"/"Enter demo dashboard"/g' \
    -e 's/"Connecting…"/"Opening demo…"/g' \
    -e 's/"Enter your router username and password."/"Enter any demo username and password."/g' \
    "$SNAPSHOT/app.js" > "$ASSETS/app.js"
python3 "$ROOT/tools/make_demo_assets.py" \
    "$SNAPSHOT/index.html" \
    "$ASSETS/index.html" \
    --version "$VERSION" \
    --router-url "$ROUTER_URL"

echo "Compiling demo resources..."
aapt2 compile --dir "$DEMO/res" -o "$BUILD/res.zip"
aapt2 link \
    -o "$BUILD/app-unsigned.apk" \
    -I "$ANDROID_JAR" \
    --manifest "$DEMO/AndroidManifest.xml" \
    -R "$BUILD/res.zip" \
    -A "$ASSETS" \
    --auto-add-overlay

echo "Compiling Java..."
{
    find "$APP/java" -name 'Json.java'
    find "$APP/java" -name 'ThemeSupport.java'
    find "$DEMO/java" -name '*.java'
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
    --out "$BUILD/$APK_NAME.apk" \
    "$BUILD/app-unsigned.apk"

apksigner verify --print-certs "$BUILD/$APK_NAME.apk"
aapt2 dump badging "$BUILD/$APK_NAME.apk" | sed -n '1,4p'

DOWNLOAD="/storage/emulated/0/Download"
RELEASE_DIR="${RELEASE_DIR:-$DOWNLOAD/ONT-Dashboard/release-assets}"
if [ -d "$DOWNLOAD" ]; then
    mkdir -p "$RELEASE_DIR"
    cp -f "$BUILD/$APK_NAME.apk" "$RELEASE_DIR/$APK_NAME.apk"
    echo "Copied to $RELEASE_DIR/$APK_NAME.apk"
fi

echo
echo "APK: $BUILD/$APK_NAME.apk"
sha256sum "$BUILD/$APK_NAME.apk"

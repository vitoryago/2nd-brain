#!/bin/bash
# Compila o aplicativo nativo do Skydive para macOS (Swift + SwiftUI, sem dependências externas).
# Uso: scripts/build_app.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP="$ROOT/app/Skydive.app"
SOURCES=("$ROOT"/app/Sources/*.swift)
ARCH="$(uname -m)"

mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
echo "Compilando Skydive.app para $ARCH…"
swiftc -O -swift-version 5 \
    -target "$ARCH-apple-macos14.0" \
    -framework AppKit -framework SwiftUI -framework AVFoundation -framework Carbon \
    -o "$APP/Contents/MacOS/Skydive" \
    "${SOURCES[@]}"

cp "$ROOT/app/Resources/Info.plist" "$APP/Contents/Info.plist"
if [ -f "$ROOT/app/Resources/AppIcon.icns" ]; then
    cp "$ROOT/app/Resources/AppIcon.icns" "$APP/Contents/Resources/AppIcon.icns"
    /usr/libexec/PlistBuddy -c "Delete :CFBundleIconFile" "$APP/Contents/Info.plist" >/dev/null 2>&1 || true
    /usr/libexec/PlistBuddy -c "Add :CFBundleIconFile string AppIcon" "$APP/Contents/Info.plist" >/dev/null
fi
# Assinatura local (ad-hoc) para o macOS guardar a permissão do microfone ligada ao app.
codesign --force --deep --sign - "$APP" >/dev/null 2>&1 || true
echo "Pronto: $APP"

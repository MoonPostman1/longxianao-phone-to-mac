#!/bin/bash
set -eu
source "$(dirname "$0")/env.sh"
app="启动龙虾脑.app"
bin="$app/Contents/MacOS/Dashboard"
if [[ -x "$bin" && "$bin" -nt scripts/mac/Dashboard.m && "$bin" -nt "$0" ]]; then exit 0; fi
mkdir -p "$app/Contents/MacOS" data/module-cache
cat > "$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>启动龙虾脑</string>
<key>CFBundleIdentifier</key><string>local.longxianao.dashboard</string>
<key>CFBundleExecutable</key><string>Dashboard</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleVersion</key><string>1</string>
<key>LSUIElement</key><true/>
</dict></plist>
PLIST
clang -O2 -Wall -fobjc-arc -fmodules-cache-path="$PWD/data/module-cache" -framework AppKit scripts/mac/Dashboard.m -o "$bin"
codesign --force --sign - "$app"
codesign --verify --strict "$app"

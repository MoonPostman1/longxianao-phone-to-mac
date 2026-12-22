#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
app="data/龙虾脑入会助手.app"
bin="$app/Contents/MacOS/Meeting"
if [[ -x "$bin" && "$bin" -nt scripts/mac/Meeting.m && "$bin" -nt "$0" ]]; then exit 0; fi
mkdir -p "$app/Contents/MacOS" data/tmp data/module-cache
cat > "$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleName</key><string>龙虾脑入会助手</string>
<key>CFBundleIdentifier</key><string>local.longxianao.meeting</string>
<key>CFBundleExecutable</key><string>Meeting</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleVersion</key><string>1</string>
<key>LSUIElement</key><true/>
</dict></plist>
PLIST
export TMPDIR="$PWD/data/tmp"
clang -O2 -Wall -Wextra -fobjc-arc -fmodules-cache-path="$PWD/data/module-cache" -framework AppKit -framework ApplicationServices scripts/mac/Meeting.m -o "$bin"
codesign --force --sign - "$app"
codesign --verify --strict "$app"

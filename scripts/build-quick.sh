#!/bin/bash
set -eu
source "$(dirname "$0")/env.sh"
app="data/龙虾脑建会助手.app"
bin="$app/Contents/MacOS/Quick"
if [[ -x "$bin" && "$bin" -nt scripts/mac/Quick.m && "$bin" -nt scripts/mac/Meeting.m && "$bin" -nt "$0" ]]; then exit 0; fi
mkdir -p "$app/Contents/MacOS" data/module-cache
cat > "$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleName</key><string>龙虾脑建会助手</string>
<key>CFBundleIdentifier</key><string>local.longxianao.quick</string>
<key>CFBundleExecutable</key><string>Quick</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleVersion</key><string>1</string>
<key>LSUIElement</key><true/>
<key>NSScreenCaptureUsageDescription</key><string>仅在手机确认建会后识别腾讯会议主页的快速会议按钮，窗口画面不保存、不上传。</string>
</dict></plist>
PLIST
clang -O2 -Wall -Wextra -fobjc-arc -fmodules-cache-path="$PWD/data/module-cache" -framework AppKit -framework ApplicationServices -framework ScreenCaptureKit -framework Vision -mmacosx-version-min=14.2 scripts/mac/Quick.m -o "$bin"
codesign --force --sign - "$app"
codesign --verify --strict "$app"

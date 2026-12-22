#!/bin/bash
set -eu
cd "$(dirname "$0")"
source scripts/env.sh
app="$PWD/data/龙虾脑入会助手.app"

# Ask the installed binary. A switch left on for an earlier build does not
# establish that macOS trusts the executable which will actually run.
read_helper_status() {
    local result_file content
    result_file="$(mktemp "$TMPDIR/meeting-status.XXXXXXXX")"
    /usr/bin/open -n -g --stdout "$result_file" "$app" --args status
    for _ in {1..60}; do
        if [[ -s "$result_file" ]]; then break; fi
        sleep .05
    done
    content="$(cat "$result_file")"
    rm -f "$result_file"
    case "$content" in
        ready|closed) echo "当前版本的辅助功能权限已生效。若已在会中，请保留原会议并打开会议详情。仅在新测试前打开空白的入会窗口。"; return 0 ;;
        permission) return 1 ;;
        *) echo "暂时无法读取助手状态。请检查本机应用是否能打开。"; exit 2 ;;
    esac
}

if [[ "${1:-}" == "--check" ]]; then
    if read_helper_status; then exit 0; fi
    echo "macOS 尚未允许当前版本的助手使用辅助功能。"
    exit 1
fi

bash scripts/build-mac.sh
if read_helper_status; then exit 0; fi
echo '只为「龙虾脑入会助手」开启辅助功能。它只处理手机确认过的腾讯会议入会操作。'
echo '如果开关已经打开，但这里仍提示未生效，请移除同名旧记录，再点「＋」添加当前版本。'
echo '按 Command + Shift + G，粘贴下方文件夹路径。末尾应为 data/，不要带空格。'
echo "$PWD/data/"
echo '看到下方匹配的 data 文件夹后按回车，单击「龙虾脑入会助手」，再点右下角「打开」。'
/usr/bin/open -R "$app"
/usr/bin/open -n -g "$app" --args request
/usr/bin/open 'x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility'
echo '正在核对当前版本的权限。此窗口最多等待两分钟，不会加入会议。'
deadline=$((SECONDS + 120))
while (( SECONDS < deadline )); do
    sleep 4
    if read_helper_status; then exit 0; fi
done
echo '尚未检测到授权。完成后可再次双击本文件检查。'

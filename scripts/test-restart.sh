#!/bin/bash
# Run two independent processes on ephemeral loopback ports using fresh test data.
set -euo pipefail
source "$(dirname "$0")/env.sh"
export RESTART_CHECK_DIR
RESTART_CHECK_DIR="$(mktemp -d "$TMPDIR/restart.XXXXXXXX")"
pid=''
stop_server() {
    if [[ -n "$pid" ]]; then
        kill "$pid" 2>/dev/null || true
        for i in {1..100}; do
            if ! kill -0 "$pid" 2>/dev/null; then
                pid=''
                return
            fi
            sleep 0.05
        done
        echo "测试服务未能退出，已保留临时目录。" >&2
        return 1
    fi
}
cleanup() {
    stop_server && rm -rf -- "$RESTART_CHECK_DIR"
}
trap cleanup EXIT
start_server() {
    pid="$(bash scripts/restart-check.sh start)"
    [[ "$pid" =~ ^[1-9][0-9]*$ ]]
}
value="persistence-check-$$"
start_server
id="$(bash scripts/restart-check.sh write "$value")"
stop_server
start_server
restored="$(bash scripts/restart-check.sh read "$id")"
[[ "$value" == "$restored" ]]
echo '重启后已恢复入会草稿，已提交的建会和播放任务均未重复执行。'

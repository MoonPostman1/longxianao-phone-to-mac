#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
: "${RESTART_CHECK_DIR:?请先设置独立的临时目录，或使用 bash scripts/test-restart.sh}"
export PYTHONDONTWRITEBYTECODE=1 MODEL_API_KEY=''
py="$PWD/backend/.venv/bin/python"
case "$1" in
 start)
    rm -f "$RESTART_CHECK_DIR/ready"
    nohup "$py" scripts/restart.py start > "$RESTART_CHECK_DIR/server.log" 2>&1 &
    pid=$!
    for i in {1..120}; do
        if test -s "$RESTART_CHECK_DIR/ready" && curl --noproxy '*' -fsS --max-time 1 "http://127.0.0.1:$(cat "$RESTART_CHECK_DIR/ready")/api/v1/health" >/dev/null 2>&1; then
            echo "$pid"; exit 0
        fi
        kill -0 "$pid" 2>/dev/null || { echo '重启检查服务未正常启动' >&2; exit 1; }
        sleep 0.1
    done
    kill "$pid" 2>/dev/null || true
    echo '重启检查启动超时' >&2; exit 1 ;;
 write|read) "$py" scripts/restart.py "$1" "$2" ;;
 stop) : ;;
 *) exit 1 ;;
esac

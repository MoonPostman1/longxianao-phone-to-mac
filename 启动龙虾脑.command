#!/bin/bash
set -eu
cd "$(dirname "$0")"
source scripts/env.sh
if [[ ! -x backend/.venv/bin/python || ! -f frontend/.next/site/monitor.html ]]; then
  bash scripts/setup.sh
fi
bash scripts/build-mac.sh
bash scripts/build-quick.sh
bash scripts/build-dashboard.sh
exec /usr/bin/open "$PWD/启动龙虾脑.app"

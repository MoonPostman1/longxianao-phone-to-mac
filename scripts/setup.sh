#!/bin/bash
set -eu
source "$(dirname "$0")/env.sh"
uv="$PWD/data/tooling/installer/bin/uv"
if [ ! -x "$uv" ]; then
    python3 -m pip install --target data/tooling/installer uv==0.14.0
fi
if [ ! -x backend/.venv/bin/python ]; then
    "$uv" python install --no-bin 3.12
    "$uv" venv --python 3.12 --managed-python backend/.venv
fi
"$uv" pip install --python backend/.venv/bin/python -r backend/requirements.txt
bash scripts/build-mac.sh
bash scripts/build-quick.sh
bash scripts/build-dashboard.sh
(
    cd frontend
    npm ci --no-audit --no-fund --prefer-offline --maxsockets=8 --fetch-retries=3 --fetch-timeout=180000
    npm run build
)

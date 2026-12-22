#!/bin/bash
set -eu
source scripts/env.sh
case "$1" in
    --lan) exec backend/.venv/bin/python scripts/serve.py --lan --open ;;
    --invite) exec backend/.venv/bin/python scripts/serve.py --invite ;;
    *) exit 1 ;;
esac

#!/bin/bash
set -eu
cd "$(dirname "$0")"
source scripts/env.sh
exec backend/.venv/bin/python scripts/serve.py --invite

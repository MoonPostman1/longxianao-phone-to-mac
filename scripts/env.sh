#!/bin/bash
set -eu
if [ -n "${BASH_VERSION:-}" ]; then
    cd "$(dirname "${BASH_SOURCE[0]}")/.."
elif [ -n "${ZSH_VERSION:-}" ]; then
    cd "$(dirname "${(%):-%x}")/.."
else
    echo '请在项目文件夹里使用 bash 或 zsh。' >&2
    return 1
fi
umask 077
mkdir -p data/tmp data/tooling
export TMPDIR="$PWD/data/tmp" PIP_CACHE_DIR="$PWD/data/pip-cache" PIP_DISABLE_PIP_VERSION_CHECK=1
export UV_CACHE_DIR="$PWD/data/uv-cache" UV_PYTHON_INSTALL_DIR="$PWD/data/tooling/python"
export npm_config_cache="$PWD/data/npm-cache" NEXT_TELEMETRY_DISABLED=1 PYTHONDONTWRITEBYTECODE=1

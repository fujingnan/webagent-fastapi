#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"

if [ ! -f "$ROOT_DIR/.env" ] && [ -f "$ROOT_DIR/.env.example" ]; then
  echo "[setup] .env 不存在，正在从 .env.example 创建..."
  cp "$ROOT_DIR/.env.example" "$ROOT_DIR/.env"
fi

mkdir -p "$ROOT_DIR/storage" "$ROOT_DIR/storage/milvus" "$ROOT_DIR/storage/models"

PYTHON_BIN=${PYTHON:-python3}
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "[setup] 未找到 $PYTHON_BIN ，请先安装 Python 3.10+ 并重试" >&2
  exit 1
fi

if [ ! -d "$ROOT_DIR/.venv" ]; then
  echo "[setup] 创建虚拟环境 .venv"
  "$PYTHON_BIN" -m venv "$ROOT_DIR/.venv"
fi

# shellcheck disable=SC1091
source "$ROOT_DIR/.venv/bin/activate"
python -m pip install --upgrade pip

echo "[setup] 安装后端依赖"
pip install -r "$BACKEND_DIR/requirements.txt"
playwright install chromium >/dev/null

pushd "$FRONTEND_DIR" >/dev/null
if [ ! -d node_modules ]; then
  echo "[setup] 安装前端依赖"
  npm install
fi
popd >/dev/null

echo "[setup] 初始化完成，可分别运行后端、Celery、前端开发服务器"

#!/bin/bash
# scripts/start.sh
# Usage: ./scripts/start.sh [dev|prod]
# Default: dev

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$PROJECT_ROOT/backend"
FRONTEND_DIR="$PROJECT_ROOT/frontend"
ENV_FILE="$PROJECT_ROOT/.env"
LOG_DIR="$PROJECT_ROOT/logs"
PID_DIR="$PROJECT_ROOT/run"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

log() {
    echo -e "${GREEN}[INFO]${NC} $1"
}
warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}
error() {
    echo -e "${RED}[ERROR]${NC} $1" >&2
    exit 1
}

# Step 0: Check dependencies
check_deps() {
    log "Checking system dependencies..."
    command -v python3 >/dev/null || error "Python 3 required"
    command -v npm >/dev/null || error "Node.js (npm) required"
    command -v redis-server >/dev/null || warn "redis-server not found (Celery may fail)"
    command -v mysql >/dev/null || warn "mysql client not found (DB init may fail)"
}

# Step 1: Setup environment
setup_env() {
    log "Setting up environment..."
    mkdir -p "$LOG_DIR" "$PID_DIR"

    # Create .env if not exists
    if [ ! -f "$ENV_FILE" ]; then
        log "Generating .env from .env.example"
        cp "$PROJECT_ROOT/.env.example" "$ENV_FILE"
    fi

    # ✅ 修正：将 relative path → absolute path in .env
    # 注意：只处理明确需要绝对路径的字段（避免误改 mysql_host 等）
    ABS_STORAGE="$PROJECT_ROOT/storage"
    ABS_USER_DATA_DIR="$ABS_STORAGE/playwright_user_data_dy"
    ABS_MILVUS_PATH="$ABS_STORAGE/milvus/milvus.db"

    # 确保存储目录存在
    mkdir -p "$ABS_USER_DATA_DIR" "$ABS_STORAGE/milvus"

    # 更新 .env 中的关键路径（使用 sed 安全替换，支持空格/= 任意格式）
    sed -i.bak \
        -e "s|^\([[:space:]]*playwright_user_data_dir[[:space:]]*=\([[:space:]]*\)\)[^[:space:]]*|\1\2$ABS_USER_DATA_DIR|" \
        -e "s|^\([[:space:]]*milvus_path[[:space:]]*=\([[:space:]]*\)\)[^[:space:]]*|\1\2$ABS_MILVUS_PATH|" \
        "$ENV_FILE" && rm -f "$ENV_FILE.bak"

    log "Updated paths in .env:"
    log "  playwright_user_data_dir = $ABS_USER_DATA_DIR"
    log "  milvus_path             = $ABS_MILVUS_PATH"

    # Backend: Install Python deps
    cd "$BACKEND_DIR"
    if [ ! -d "venv" ] && ! command -v conda &>/dev/null; then
        log "Creating Python virtual environment..."
        python3 -m venv venv
    fi

    if command -v conda &>/dev/null; then
        log "Activating conda environment 'wenbany'"
        eval "$(conda shell.bash hook)"
        if conda env list | grep -q "wenbany"; then
            conda activate wenbany
        else
            error "Conda env 'wenbany' not found. Run: conda create -n wenbany python=3.10"
        fi
    elif [ -f "venv/bin/activate" ]; then
        log "Activating virtual environment"
        source venv/bin/activate
    else
        warn "No conda/venv found, using system Python"
    fi

    pip install -r requirements.txt -U

    # Frontend: Install Node deps
    cd "$FRONTEND_DIR"
    if [ ! -d "node_modules" ]; then
        log "Installing frontend dependencies..."
        npm ci --no-fund --no-audit
    fi
}

# Step 2: Start services (non-blocking)
start_backend() {
    log "Starting FastAPI backend (run.py)..."
    cd "$BACKEND_DIR"
    nohup python run.py > "$LOG_DIR/backend.log" 2>&1 &
    BACKEND_PID=$!
    echo $BACKEND_PID > "$PID_DIR/backend.pid"
    log "Backend PID: $BACKEND_PID (log: $LOG_DIR/backend.log)"
}

start_celery() {
    log "Starting Celery worker..."
    cd "$BACKEND_DIR"
    nohup celery -A app.celery_app worker --loglevel=INFO --pool=solo \
        > "$LOG_DIR/celery.log" 2>&1 &
    CELERY_PID=$!
    echo $CELERY_PID > "$PID_DIR/celery.pid"
    log "Celery PID: $CELERY_PID (log: $LOG_DIR/celery.log)"
}

start_frontend() {
    log "Starting frontend (npm run dev)..."
    cd "$FRONTEND_DIR"
    nohup npm run dev > "$LOG_DIR/frontend.log" 2>&1 &
    FRONTEND_PID=$!
    echo $FRONTEND_PID > "$PID_DIR/frontend.pid"
    log "Frontend PID: $FRONTEND_PID (log: $LOG_DIR/frontend.log)"
    log "Frontend will be available at http://localhost:5173"
}

# Step 3: Health check
wait_for_services() {
    log "Waiting for services to start..."
    sleep 5

    # Check backend
    if curl -s http://localhost:8000/health >/dev/null; then
        log "✅ Backend is UP"
    else
        error "Backend not responding on :8000 (check $LOG_DIR/backend.log)"
    fi

    # Check redis (for Celery)
    if timeout 2 redis-cli ping | grep -q "PONG"; then
        log "✅ Redis is UP"
    else
        warn "Redis not responding — Celery tasks may fail"
    fi
}

# Step 4: Cleanup on exit
cleanup() {
    log "Shutting down services..."
    for svc in backend celery frontend; do
        PID_FILE="$PID_DIR/$svc.pid"
        if [ -f "$PID_FILE" ]; then
            PID=$(cat "$PID_FILE")
            if kill -0 $PID 2>/dev/null; then
                kill $PID
                wait $PID 2>/dev/null || true
                log "Stopped $svc (PID: $PID)"
            fi
            rm -f "$PID_FILE"
        fi
    done
    exit 0
}

# Main
main() {
    MODE=${1:-dev}
    log "Starting Web Agent in $MODE mode..."

    check_deps
    setup_env

    trap cleanup EXIT INT TERM

    start_backend
    start_celery
    [ "$MODE" = "dev" ] && start_frontend

    wait_for_services

    if [ "$MODE" = "dev" ]; then
        log "🚀 All services started! Open http://localhost:5173"
        log "Press Ctrl+C to stop."
        tail -f "$LOG_DIR/backend.log" "$LOG_DIR/celery.log" "$LOG_DIR/frontend.log" | grep -E --line-buffered "INFO|WARN|ERROR"
    else
        log "✅ Production services started (no frontend dev server)"
        log "Backend: http://localhost:8000"
        log "Use 'scripts/stop.sh' to stop."
        sleep infinity
    fi
}

main "$@"
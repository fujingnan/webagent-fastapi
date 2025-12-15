#!/bin/bash
# scripts/stop.sh
# Gracefully stop all services with process tree cleanup

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PID_DIR="$PROJECT_ROOT/run"
LOG_DIR="$PROJECT_ROOT/logs"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log() { echo -e "${GREEN}[INFO]${NC} $1"; }
warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
error() { echo -e "${RED}[ERROR]${NC} $1" >&2; }

# Kill process tree (parent + children)
kill_tree() {
    local pid=$1
    if [[ -z "$pid" ]] || ! kill -0 "$pid" 2>/dev/null; then
        return 0
    fi

    # Get child PIDs recursively (Linux/macOS compatible)
    if command -v pstree &>/dev/null && [[ "$OSTYPE" == "linux"* ]]; then
        # Linux: use pstree -p
        children=$(pstree -p "$pid" | grep -o '([0-9]\+)' | grep -o '[0-9]\+' | sort -nr)
    elif command -v pgrep &>/dev/null; then
        # macOS/Linux: pgrep -P
        children=$(pgrep -P "$pid" 2>/dev/null || true)
        # Recursive collect
        local all_children=()
        queue=("$pid")
        while [[ ${#queue[@]} -gt 0 ]]; do
            current=${queue[0]}
            queue=("${queue[@]:1}")
            new_children=$(pgrep -P "$current" 2>/dev/null || true)
            for c in $new_children; do
                all_children+=("$c")
                queue+=("$c")
            done
        done
        children=$(printf "%s\n" "${all_children[@]}" | sort -nr)
    else
        children=""
    fi

    # Kill children first, then parent
    for child in $children; do
        if [[ -n "$child" ]] && kill -0 "$child" 2>/dev/null; then
            kill "$child" 2>/dev/null && log "Killed child PID: $child"
        fi
    done

    # Kill parent
    if kill -0 "$pid" 2>/dev/null; then
        kill "$pid" 2>/dev/null
        wait "$pid" 2>/dev/null || true
        log "Stopped main process PID: $pid"
    fi
}

# Stop service by name
stop_service() {
    local name=$1
    local pid_file="$PID_DIR/${name}.pid"

    if [[ ! -f "$pid_file" ]]; then
        warn "No PID file for '$name' ($pid_file)"
        return 0
    fi

    local pid
    pid=$(cat "$pid_file" 2>/dev/null || echo "")
    if [[ -z "$pid" ]] || ! kill -0 "$pid" 2>/dev/null; then
        warn "'$name' not running (PID $pid)"
        rm -f "$pid_file"
        return 0
    fi

    log "Stopping '$name' (PID: $pid)..."
    kill_tree "$pid"
    rm -f "$pid_file"
}

# Main
main() {
    log "Stopping Web Agent services..."

    # Services in reverse start order
    for svc in frontend celery backend; do
        stop_service "$svc"
    done

    # Cleanup leftover processes (safety net)
    local leftover_pids
    leftover_pids=$(pgrep -f "python.*run\.py\|celery.*worker\|vite" 2>/dev/null || true)
    if [[ -n "$leftover_pids" ]]; then
        warn "Found leftover processes, force killing..."
        echo "$leftover_pids" | xargs kill -9 2>/dev/null || true
    fi

    # Cleanup log rotation (keep last 5)
    if [[ -d "$LOG_DIR" ]]; then
        find "$LOG_DIR" -name "*.log" -type f -mtime +7 -delete 2>/dev/null || true
    fi

    log "✅ All services stopped."
}

main "$@"
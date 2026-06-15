#!/usr/bin/env bash
set -e

ROOT="$(cd "$(dirname "$0")" && pwd)"
PID_FILE="$ROOT/.running.pids"
LOG_DIR="$ROOT/logs"
BACKEND_PORT="${EXTILT_BACKEND_PORT:-6868}"
FRONTEND_PORT="${EXTILT_FRONTEND_PORT:-6869}"

# ── helpers ────────────────────────────────────────────────────────────────

_usage() {
    echo "Usage: $0 {start|stop|restart|status}"
    exit 1
}

_status() {
    local backend_ok=0 frontend_ok=0
    lsof -ti:$BACKEND_PORT >/dev/null 2>&1 && backend_ok=1
    lsof -ti:$FRONTEND_PORT >/dev/null 2>&1 && frontend_ok=1

    echo "ExTilt status:"
    if [ "$backend_ok" = "1" ]; then
        echo "  Backend  : running (port $BACKEND_PORT) — PID $(lsof -ti:$BACKEND_PORT | head -1)"
    else
        echo "  Backend  : stopped"
    fi
    if [ "$frontend_ok" = "1" ]; then
        echo "  Frontend : running (port $FRONTEND_PORT) — PID $(lsof -ti:$FRONTEND_PORT | head -1)"
    else
        echo "  Frontend : stopped"
    fi

    if [ "$backend_ok" = "1" ] && [ "$frontend_ok" = "1" ]; then
        echo "  Frontend: http://$(hostname -I 2>/dev/null | awk '{print $1}'):$FRONTEND_PORT"
        echo "  API:      http://$(hostname -I 2>/dev/null | awk '{print $1}'):$BACKEND_PORT/api/health"
    fi

    [ "$backend_ok" = "1" ] && [ "$frontend_ok" = "1" ]
}

_stop() {
    echo "=== Stopping ExTilt ==="
    _kill_port $BACKEND_PORT
    _kill_port $FRONTEND_PORT
    rm -f "$PID_FILE"
    echo "Done."
}

_kill_port() {
    local port=$1
    local pids
    pids=$(lsof -ti:$port 2>/dev/null || true)
    if [ -z "$pids" ]; then
        echo "Port $port: free"
        return
    fi
    for pid in $pids; do
        echo -n "Killing PID $pid (port $port)... "
        kill "$pid" 2>/dev/null || true
        for _ in $(seq 1 10); do
            kill -0 "$pid" 2>/dev/null || break
            sleep 0.3
        done
        kill -9 "$pid" 2>/dev/null || true
        echo "stopped"
    done
}

_start() {
    _stop  # always clean up first

    echo "=== Starting ExTilt ==="
    mkdir -p "$LOG_DIR"

    # Default browse roots: / allows browsing from filesystem root.
    # Set EXTILT_BROWSE_ROOTS to restrict, e.g. "/home,/data,/mnt"
    export EXTILT_BROWSE_ROOTS="${EXTILT_BROWSE_ROOTS:-/}"

    # Set EXTILT_BROWSE_BLACKLIST to exclude paths even within whitelisted roots.
    export EXTILT_BROWSE_BLACKLIST="${EXTILT_BROWSE_BLACKLIST:-/proc,/sys,/dev,/run}"

    # Backend
    echo -n "Backend (FastAPI :$BACKEND_PORT)... "
    cd "$ROOT/backend"
    uv run uvicorn app.main:app --host 0.0.0.0 --port $BACKEND_PORT \
        > "$LOG_DIR/backend.log" 2>&1 &
    echo "PID $!"

    # Frontend
    echo -n "Frontend (Vite :$FRONTEND_PORT)... "
    cd "$ROOT/frontend"
    ./node_modules/.bin/vite --host 0.0.0.0 --port $FRONTEND_PORT \
        > "$LOG_DIR/frontend.log" 2>&1 &
    echo "PID $!"

    # Save PIDs
    jobs -p > "$PID_FILE" 2>/dev/null || true
    cd "$ROOT"

    sleep 2

    # Verify
    local backend_ok=0 frontend_ok=0
    kill -0 "$(jobs -p | head -1)" 2>/dev/null && backend_ok=1 || backend_ok=$(lsof -ti:$BACKEND_PORT >/dev/null 2>&1 && echo 1 || echo 0)
    frontend_ok=$(lsof -ti:$FRONTEND_PORT >/dev/null 2>&1 && echo 1 || echo 0)

    if [ "$backend_ok" = "1" ] && [ "$frontend_ok" = "1" ]; then
        echo ""
        echo "=== ExTilt running ==="
        echo "  Frontend: http://$(hostname -I 2>/dev/null | awk '{print $1}'):$FRONTEND_PORT"
        echo "  Backend:  http://$(hostname -I 2>/dev/null | awk '{print $1}'):$BACKEND_PORT"
        echo "  API:      http://$(hostname -I 2>/dev/null | awk '{print $1}'):$BACKEND_PORT/api/health"
        echo ""
        echo "  Logs:     $LOG_DIR/"
        echo "  Manage:   $0 {stop|restart|status}"
    else
        echo ""
        echo "WARNING: Some services failed. Backend=$backend_ok Frontend=$frontend_ok"
        echo "Check logs in $LOG_DIR/"
        exit 1
    fi
}

# ── main ────────────────────────────────────────────────────────────────────

case "${1:-}" in
    start)   _start ;;
    stop)    _stop ;;
    restart) _stop; sleep 1; _start ;;
    status)  _status ;;
    *)       _usage ;;
esac

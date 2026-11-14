#!/usr/bin/env bash
# ==============================================================================
# VeriScholar One-Command Application Launcher (start-project)
# ==============================================================================
# Starts all components required for local development:
#   1. PostgreSQL 16 (pgvector) & Redis 7 infrastructure
#   2. Automatic DB schema initialization (18 tables, OCC, HNSW/GIN indexes)
#   3. FastAPI Backend API (:8000)
#   4. Vite Frontend Web (:5173)
# ==============================================================================
set -eo pipefail

# Resolve repository root directory, handling symlinks
TARGET="${BASH_SOURCE[0]}"
while [ -L "$TARGET" ]; do
    DIR="$(cd -P "$(dirname "$TARGET")" && pwd)"
    TARGET="$(readlink "$TARGET")"
    [[ "$TARGET" != /* ]] && TARGET="$DIR/$TARGET"
done
SCRIPT_DIR="$(cd -P "$(dirname "$TARGET")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$ROOT_DIR"

# Paths & Directories
RUN_DIR="$ROOT_DIR/storage/run"
LOGS_DIR="$ROOT_DIR/storage/logs"
API_PID_FILE="$RUN_DIR/api.pid"
WEB_PID_FILE="$RUN_DIR/web.pid"
API_LOG="$LOGS_DIR/api.log"
WEB_LOG="$LOGS_DIR/web.log"

mkdir -p "$RUN_DIR" "$LOGS_DIR"

# Colors & Formatting
BOLD='\033[1m'
CYAN='\033[0;36m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
GRAY='\033[0;90m'
NC='\033[0m'

# Helper Loggers
log_info()    { echo -e "${CYAN}[INFO]${NC} $1"; }
log_success() { echo -e "${GREEN}[OK]${NC} $1"; }
log_warn()    { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error()   { echo -e "${RED}[ERROR]${NC} $1"; }

# ------------------------------------------------------------------------------
# Port & PID Inspection Utilities
# ------------------------------------------------------------------------------
is_port_open() {
    local port="$1"
    timeout 0.5 bash -c "echo > /dev/tcp/127.0.0.1/$port" 2>/dev/null
}

get_port_pids() {
    local port="$1"
    if command -v lsof >/dev/null 2>&1; then
        lsof -ti:"$port" 2>/dev/null || true
    elif command -v fuser >/dev/null 2>&1; then
        fuser "$port"/tcp 2>/dev/null || true
    fi
}

get_service_pid() {
    local port="$1"
    local pid_file="$2"
    local port_pids
    port_pids="$(get_port_pids "$port" | tr '\n' ' ' | xargs)"
    if [ -n "$port_pids" ]; then
        echo "$port_pids"
        return 0
    fi
    if [ -f "$pid_file" ]; then
        local file_pid
        file_pid="$(cat "$pid_file" 2>/dev/null || true)"
        if [ -n "$file_pid" ] && kill -0 "$file_pid" 2>/dev/null; then
            echo "$file_pid"
            return 0
        fi
    fi
    echo ""
}

wait_for_port() {
    local port="$1"
    local timeout_secs="${2:-15}"
    local elapsed=0
    while [ "$elapsed" -lt "$timeout_secs" ]; do
        if is_port_open "$port"; then
            return 0
        fi
        sleep 0.5
        elapsed=$((elapsed + 1))
    done
    return 1
}

wait_for_http() {
    local url="$1"
    local timeout_secs="${2:-25}"
    local elapsed=0
    while [ "$elapsed" -lt "$timeout_secs" ]; do
        if curl -s -f -o /dev/null "$url" 2>/dev/null; then
            return 0
        fi
        sleep 0.5
        elapsed=$((elapsed + 1))
    done
    return 1
}

# ------------------------------------------------------------------------------
# Banner Display
# ------------------------------------------------------------------------------
print_banner() {
    echo -e "${BOLD}${CYAN}======================================================================${NC}"
    echo -e "${BOLD}${CYAN}  🎓  VeriScholar MVP — Full-Cycle Research & Writing Assistant     ${NC}"
    echo -e "${BOLD}${CYAN}======================================================================${NC}"
    echo -e "  ${GREEN}🌐  Frontend Web UI:${NC}    ${BOLD}http://localhost:5173${NC}"
    echo -e "  ${GREEN}⚡  Backend API:${NC}        ${BOLD}http://localhost:8000${NC}"
    echo -e "  ${GREEN}📚  OpenAPI Docs:${NC}       ${BOLD}http://localhost:8000/docs${NC}"
    echo -e "  ${GREEN}❤️   Health Probe:${NC}       ${BOLD}http://localhost:8000/health${NC}"
    echo -e "  ${GRAY}🐘  PostgreSQL:${NC}         127.0.0.1:5432 (pgvector active)"
    echo -e "  ${GRAY}🔴  Redis Cache:${NC}        127.0.0.1:6379"
    echo -e "${BOLD}${CYAN}----------------------------------------------------------------------${NC}"
    echo -e "  ${GRAY}API Log:${NC}  storage/logs/api.log"
    echo -e "  ${GRAY}Web Log:${NC}  storage/logs/web.log"
    echo -e "${BOLD}${CYAN}======================================================================${NC}"
}

# ------------------------------------------------------------------------------
# Prerequisites & Environment Validation
# ------------------------------------------------------------------------------
check_prerequisites() {
    log_info "Verifying development environment prerequisites..."

    # 1. Check Python >= 3.12 & uv
    if ! command -v uv >/dev/null 2>&1; then
        log_error "uv package manager not found. Please install uv (https://astral.sh/uv)."
        exit 1
    fi

    # 2. Check Node.js & npm/pnpm
    if ! command -v node >/dev/null 2>&1; then
        log_warn "Node.js not found in PATH. Ensure Node.js 22+ is available for the web app."
    fi

    # 3. Canonical .env file check
    if [ ! -f ".env" ]; then
        if [ -f ".env.example" ]; then
            log_info "No .env found. Copying .env.example -> .env..."
            cp .env.example .env
        else
            log_error ".env or .env.example missing."
            exit 1
        fi
    fi

    # 4. Canonical symlink apps/api/.env -> ../../.env
    mkdir -p apps/api
    if [ ! -L "apps/api/.env" ] || [ "$(readlink apps/api/.env)" != "../../.env" ]; then
        ln -sf ../../.env apps/api/.env
    fi

    # 5. Frontend node_modules check
    if [ ! -d "apps/web/node_modules" ]; then
        log_info "Installing frontend dependencies (apps/web/node_modules missing)..."
        if command -v pnpm >/dev/null 2>&1; then
            pnpm --prefix apps/web install
        else
            npm --prefix apps/web install
        fi
    fi
}

# ------------------------------------------------------------------------------
# Infrastructure Services (Postgres & Redis)
# ------------------------------------------------------------------------------
start_infrastructure() {
    local pg_ok=0
    local redis_ok=0

    is_port_open 5432 && pg_ok=1
    is_port_open 6379 && redis_ok=1

    if [ "$pg_ok" -eq 1 ] && [ "$redis_ok" -eq 1 ]; then
        log_success "PostgreSQL (5432) and Redis (6379) are active."
        return 0
    fi

    log_info "Starting missing infrastructure via Docker Compose (PostgreSQL / Redis)..."
    if command -v docker >/dev/null 2>&1; then
        if docker info >/dev/null 2>&1; then
            docker compose up -d postgres redis
        elif command -v sudo >/dev/null 2>&1 && sudo -n docker info >/dev/null 2>&1; then
            sudo docker compose up -d postgres redis
        else
            log_warn "Docker socket requires elevated privileges or is host-managed."
            docker compose up -d postgres redis 2>/dev/null || true
        fi
    else
        log_warn "Docker not installed. Assuming host-managed PostgreSQL and Redis."
    fi

    # Wait for ports to become available
    if [ "$pg_ok" -eq 0 ]; then
        log_info "Waiting for PostgreSQL on port 5432..."
        if wait_for_port 5432 15; then
            log_success "PostgreSQL is ready."
        else
            log_warn "PostgreSQL not detected on port 5432 after timeout. Continuing anyway..."
        fi
    fi

    if [ "$redis_ok" -eq 0 ]; then
        log_info "Waiting for Redis on port 6379..."
        if wait_for_port 6379 10; then
            log_success "Redis is ready."
        else
            log_warn "Redis not detected on port 6379 after timeout. Continuing anyway..."
        fi
    fi
}

# ------------------------------------------------------------------------------
# Database Migration & Bootstrap
# ------------------------------------------------------------------------------
bootstrap_database() {
    log_info "Verifying database schema and HNSW/GIN indexes..."
    if uv run python -m api.db.init_db >/dev/null 2>&1; then
        log_success "Database schema is synchronized."
    else
        log_warn "Database bootstrap check encountered an issue (retrying with verbose log)..."
        uv run python -m api.db.init_db || true
    fi

    if [ "$DO_SEED" -eq 1 ]; then
        log_info "Seeding database with default user and landmark papers (--if-empty)..."
        uv run python scripts/dev/seed.py --if-empty
    fi
}

# ------------------------------------------------------------------------------
# Status Command
# ------------------------------------------------------------------------------
status_services() {
    echo -e "${BOLD}${CYAN}=== VeriScholar Services Status ===${NC}"

    # Postgres
    if is_port_open 5432; then
        echo -e "  🐘 PostgreSQL (5432):     ${GREEN}ACTIVE${NC}"
    else
        echo -e "  🐘 PostgreSQL (5432):     ${RED}STOPPED${NC}"
    fi

    # Redis
    if is_port_open 6379; then
        echo -e "  🔴 Redis (6379):          ${GREEN}ACTIVE${NC}"
    else
        echo -e "  🔴 Redis (6379):          ${RED}STOPPED${NC}"
    fi

    # API
    local api_pid
    api_pid="$(get_service_pid 8000 "$API_PID_FILE")"
    if is_port_open 8000; then
        if [ -n "$api_pid" ]; then
            echo -e "  ⚡ Backend API (8000):     ${GREEN}RUNNING${NC} (PID: $api_pid)"
        else
            echo -e "  ⚡ Backend API (8000):     ${GREEN}RUNNING${NC}"
        fi
    else
        echo -e "  ⚡ Backend API (8000):     ${RED}STOPPED${NC}"
    fi

    # Web
    local web_pid
    web_pid="$(get_service_pid 5173 "$WEB_PID_FILE")"
    if is_port_open 5173; then
        if [ -n "$web_pid" ]; then
            echo -e "  🌐 Frontend Web (5173):    ${GREEN}RUNNING${NC} (PID: $web_pid)"
        else
            echo -e "  🌐 Frontend Web (5173):    ${GREEN}RUNNING${NC}"
        fi
    else
        echo -e "  🌐 Frontend Web (5173):    ${RED}STOPPED${NC}"
    fi
}

# ------------------------------------------------------------------------------
# Stop Command
# ------------------------------------------------------------------------------
stop_services() {
    log_info "Stopping VeriScholar services..."

    # Stop API
    local api_pids
    api_pids="$(get_service_pid 8000 "$API_PID_FILE")"
    if [ -n "$api_pids" ]; then
        for pid in $api_pids; do
            kill "$pid" 2>/dev/null || true
        done
        log_info "Sent termination signal to Backend API (PID: $api_pids)"
    fi
    rm -f "$API_PID_FILE"

    # Stop Web
    local web_pids
    web_pids="$(get_service_pid 5173 "$WEB_PID_FILE")"
    if [ -n "$web_pids" ]; then
        for pid in $web_pids; do
            kill "$pid" 2>/dev/null || true
        done
        log_info "Sent termination signal to Frontend Web (PID: $web_pids)"
    fi
    rm -f "$WEB_PID_FILE"

    # Clean any orphan processes bound to ports 8000 or 5173
    if command -v fuser >/dev/null 2>&1; then
        fuser -k 8000/tcp 2>/dev/null || true
        fuser -k 5173/tcp 2>/dev/null || true
    fi

    sleep 1
    log_success "All VeriScholar application services stopped."
}

# ------------------------------------------------------------------------------
# Launch in Daemon Mode (Background)
# ------------------------------------------------------------------------------
start_daemon() {
    check_prerequisites
    start_infrastructure
    bootstrap_database

    # Check if already running
    if is_port_open 8000 && is_port_open 5173; then
        log_warn "VeriScholar is already running on ports 8000 and 5173."
        print_banner
        return 0
    fi

    # Start Backend API with setsid detachment
    if ! is_port_open 8000; then
        log_info "Starting Backend API in background (logs: storage/logs/api.log)..."
        setsid uv run --package api api </dev/null > "$API_LOG" 2>&1 &
        sleep 0.5
    else
        log_info "Backend API is already running on port 8000."
    fi

    # Start Frontend Web with setsid detachment
    if ! is_port_open 5173; then
        log_info "Starting Frontend Web in background (logs: storage/logs/web.log)..."
        setsid nohup npm --prefix apps/web run dev -- --host 0.0.0.0 </dev/null > "$WEB_LOG" 2>&1 &
        sleep 0.5
    else
        log_info "Frontend Web is already running on port 5173."
    fi

    # Health probe verification
    log_info "Waiting for Backend API health check (http://127.0.0.1:8000/health)..."
    if wait_for_http "http://127.0.0.1:8000/health" 25; then
        log_success "Backend API is healthy."
    else
        log_warn "Backend API health check timed out; inspecting storage/logs/api.log"
    fi

    # Frontend port verification
    log_info "Waiting for Frontend Web server (http://127.0.0.1:5173)..."
    if wait_for_port 5173 15; then
        log_success "Frontend Web is ready."
    else
        log_warn "Frontend Web port check timed out; inspecting storage/logs/web.log"
    fi

    # Store listening PIDs
    local api_pid
    api_pid="$(get_port_pids 8000 | head -n 1)"
    [ -n "$api_pid" ] && echo "$api_pid" > "$API_PID_FILE"

    local web_pid
    web_pid="$(get_port_pids 5173 | head -n 1)"
    [ -n "$web_pid" ] && echo "$web_pid" > "$WEB_PID_FILE"

    echo ""
    print_banner
    log_success "VeriScholar started successfully in background."
    echo -e "  To check status:   ${BOLD}npm run status${NC} (or bash scripts/start-project.sh --status)"
    echo -e "  To stream logs:    ${BOLD}bash scripts/start-project.sh --logs${NC}"
    echo -e "  To stop services:  ${BOLD}npm run stop${NC} (or bash scripts/start-project.sh --stop)\n"
}

# ------------------------------------------------------------------------------
# Launch in Foreground Mode (Interactive)
# ------------------------------------------------------------------------------
start_foreground() {
    check_prerequisites
    start_infrastructure
    bootstrap_database

    # Ensure ports are clean
    if is_port_open 8000 || is_port_open 5173; then
        log_warn "Existing process detected on ports 8000/5173. Cleaning up..."
        stop_services
    fi

    local API_PID=""
    local WEB_PID=""

    cleanup() {
        echo -e "\n${YELLOW}Shutting down VeriScholar dev services...${NC}"
        [ -n "$API_PID" ] && kill "$API_PID" 2>/dev/null || true
        [ -n "$WEB_PID" ] && kill "$WEB_PID" 2>/dev/null || true
        rm -f "$API_PID_FILE" "$WEB_PID_FILE"
        if command -v fuser >/dev/null 2>&1; then
            fuser -k 8000/tcp 2>/dev/null || true
            fuser -k 5173/tcp 2>/dev/null || true
        fi
        echo -e "${GREEN}VeriScholar services stopped cleanly.${NC}"
        exit 0
    }
    trap cleanup SIGINT SIGTERM EXIT

    log_info "Starting Backend API (:8000)..."
    uv run --package api api > "$API_LOG" 2>&1 &
    API_PID=$!
    echo "$API_PID" > "$API_PID_FILE"

    log_info "Starting Frontend Web (:5173)..."
    npm --prefix apps/web run dev -- --host 0.0.0.0 > "$WEB_LOG" 2>&1 &
    WEB_PID=$!
    echo "$WEB_PID" > "$WEB_PID_FILE"

    # Wait for ready
    log_info "Waiting for service availability..."
    wait_for_http "http://127.0.0.1:8000/health" 25 || true
    wait_for_port 5173 15 || true

    echo ""
    print_banner
    echo -e "${YELLOW}Streaming combined logs below. Press [Ctrl+C] to stop all services.${NC}\n"

    # Stream logs live to terminal
    tail -n 20 -f "$API_LOG" "$WEB_LOG" &
    local TAIL_PID=$!

    # Wait for either process to terminate
    wait "$API_PID" "$WEB_PID" 2>/dev/null || true
    kill "$TAIL_PID" 2>/dev/null || true
}

# ------------------------------------------------------------------------------
# Stream Logs
# ------------------------------------------------------------------------------
show_logs() {
    log_info "Streaming logs from $API_LOG and $WEB_LOG (Ctrl+C to exit)..."
    touch "$API_LOG" "$WEB_LOG"
    tail -n 50 -f "$API_LOG" "$WEB_LOG"
}

# ------------------------------------------------------------------------------
# Help Guide
# ------------------------------------------------------------------------------
show_help() {
    cat << EOF
VeriScholar Application Launcher (start-project)

Usage:
  bash scripts/start-project.sh [command|option]
  npm run [start|dev|status|stop]

Commands & Options:
  (no args)             Auto-detect mode (foreground if interactive terminal, daemon if scripted)
  -d, --daemon, start   Start all services in background (daemon mode)
  -f, --foreground      Start in foreground with live log streaming (Ctrl+C stops)
  --seed                Seed database with default user and landmark papers (--if-empty)
  --stop, stop          Stop running backend, frontend, and cleanup processes
  --restart, restart    Restart all services cleanly
  --status, status      Display health and port status of all services
  --logs, logs          Follow active service logs in terminal
  -h, --help, help      Show this usage guide

Endpoints:
  Frontend Web UI:      http://localhost:5173
  Backend API Docs:     http://localhost:8000/docs
  Backend Health Probe: http://localhost:8000/health
  PostgreSQL Database:  127.0.0.1:5432
  Redis In-Memory:      127.0.0.1:6379
EOF
}

# ------------------------------------------------------------------------------
# CLI Router
# ------------------------------------------------------------------------------
ACTION=""
DO_SEED=0

while [ $# -gt 0 ]; do
    case "$1" in
        --seed)
            DO_SEED=1
            shift
            ;;
        -d|--daemon|daemon|start)
            ACTION="start"
            shift
            ;;
        -f|--foreground|foreground)
            ACTION="foreground"
            shift
            ;;
        --stop|stop)
            ACTION="stop"
            shift
            ;;
        --restart|restart)
            ACTION="restart"
            shift
            ;;
        --status|status)
            ACTION="status"
            shift
            ;;
        --logs|logs)
            ACTION="logs"
            shift
            ;;
        -h|--help|help)
            ACTION="help"
            shift
            ;;
        *)
            log_error "Unknown option '$1'."
            show_help
            exit 1
            ;;
    esac
done

case "$ACTION" in
    start)
        start_daemon
        ;;
    foreground)
        start_foreground
        ;;
    stop)
        stop_services
        ;;
    restart)
        stop_services
        sleep 1
        start_daemon
        ;;
    status)
        status_services
        ;;
    logs)
        show_logs
        ;;
    help)
        show_help
        ;;
    "")
        # Default behavior:
        # If run interactively in a TTY terminal, start in foreground.
        # If run non-interactively (e.g. background task or agent execution), run in daemon mode.
        if [ -t 0 ]; then
            start_foreground
        else
            start_daemon
        fi
        ;;
esac

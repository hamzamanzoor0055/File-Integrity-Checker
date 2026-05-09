#!/bin/bash
# ============================================================
# cron.sh — Cron Job Installer for File Integrity Checker
# Target OS : Ubuntu 22.04+
# Purpose   : Schedule checker.py to run every night at midnight
#             and log results to logs/cron_YYYYMMDD.log
# Usage     : bash cron.sh [--install | --remove | --status]
# ============================================================

set -euo pipefail

# ── Colour helpers ──────────────────────────────────────────
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
BOLD='\033[1m'
RESET='\033[0m'

log_info()    { echo -e "${CYAN}[CRON]${RESET}  $*"; }
log_success() { echo -e "${GREEN}[CRON]${RESET}  $*"; }
log_warn()    { echo -e "${YELLOW}[CRON]${RESET}  $*"; }
log_error()   { echo -e "${RED}[CRON]${RESET}  $*" >&2; }

# ── Paths ───────────────────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCANNER_SH="${SCRIPT_DIR}/scanner.sh"
CHECKER_PY="${SCRIPT_DIR}/checker.py"
REPORTER_PY="${SCRIPT_DIR}/reporter.py"
LOG_DIR="${SCRIPT_DIR}/logs"
CRON_LOG="${LOG_DIR}/cron_\$(date +\%Y\%m\%d).log"

# The cron entry marker — used to identify and manage our cron job
CRON_MARKER="# FileIntegrityChecker"

# Load target dir from config
TARGET_DIR=""
if [[ -f "${SCRIPT_DIR}/config.txt" ]]; then
    TARGET_DIR=$(grep -E '^TARGET_DIR\s*=' "${SCRIPT_DIR}/config.txt" \
                 | sed 's/TARGET_DIR\s*=\s*//' | tr -d '"' | tr -d "'" | xargs)
fi

# ── Banner ──────────────────────────────────────────────────
print_banner() {
    echo -e "${BOLD}${CYAN}"
    echo "╔══════════════════════════════════════════════════╗"
    echo "║      File Integrity Checker — Cron Installer     ║"
    echo "╚══════════════════════════════════════════════════╝"
    echo -e "${RESET}"
}

# ── Usage ───────────────────────────────────────────────────
usage() {
    echo "Usage: bash cron.sh [OPTION]"
    echo ""
    echo "Options:"
    echo "  --install   Install the nightly cron job (default)"
    echo "  --remove    Remove the cron job"
    echo "  --status    Show current cron jobs for this user"
    echo "  --test      Run the check immediately (dry run)"
    echo "  --help      Show this message"
    exit 0
}

# ── Ensure logs directory ───────────────────────────────────
ensure_log_dir() {
    mkdir -p "${LOG_DIR}"
    log_info "Log directory: ${LOG_DIR}"
}

# ── Check dependencies ──────────────────────────────────────
check_deps() {
    command -v python3 &>/dev/null || {
        log_error "python3 not found. Run: sudo bash setup.sh"
        exit 1
    }
    command -v crontab &>/dev/null || {
        log_error "crontab not found. Run: sudo apt install cron"
        exit 1
    }
    [[ -f "${CHECKER_PY}" ]] || {
        log_error "checker.py not found at: ${CHECKER_PY}"
        exit 1
    }
}

# ── Build the cron command ──────────────────────────────────
build_cron_command() {
    # Run at midnight (00:00) every day
    # Logs output (stdout + stderr) to a date-stamped log file
    local target_arg=""
    if [[ -n "${TARGET_DIR}" ]]; then
        target_arg="--target \"${TARGET_DIR}\""
    fi

    echo "0 0 * * * " \
         "cd \"${SCRIPT_DIR}\" && " \
         "python3 \"${CHECKER_PY}\" --mode check ${target_arg} " \
         ">> \"${LOG_DIR}/cron_\$(date +%%Y%%m%%d).log\" 2>&1 ; " \
         "python3 \"${REPORTER_PY}\" " \
         ">> \"${LOG_DIR}/cron_\$(date +%%Y%%m%%d).log\" 2>&1 " \
         "${CRON_MARKER}"
}

# ── Install cron job ────────────────────────────────────────
install_cron() {
    log_info "Installing nightly cron job (midnight)..."

    # Check if already installed
    if crontab -l 2>/dev/null | grep -q "${CRON_MARKER}"; then
        log_warn "Cron job already exists. Remove it first with --remove."
        return
    fi

    local cron_line
    cron_line=$(build_cron_command)

    # Append to existing crontab (create if none)
    (crontab -l 2>/dev/null || true; echo "${cron_line}") | crontab -

    log_success "Cron job installed."
    echo ""
    echo -e "  ${BOLD}Schedule:${RESET} Every day at ${CYAN}00:00 (midnight)${RESET}"
    echo -e "  ${BOLD}Command :${RESET} python3 checker.py --mode check"
    echo -e "  ${BOLD}Logs    :${RESET} ${LOG_DIR}/cron_YYYYMMDD.log"
    echo ""
    echo -e "  ${YELLOW}Tip:${RESET} View logs with:"
    echo -e "    tail -f ${LOG_DIR}/cron_\$(date +%Y%m%d).log"
}

# ── Remove cron job ─────────────────────────────────────────
remove_cron() {
    log_info "Removing File Integrity Checker cron job..."

    if ! crontab -l 2>/dev/null | grep -q "${CRON_MARKER}"; then
        log_warn "No cron job found with marker: ${CRON_MARKER}"
        return
    fi

    # Filter out our line and reload crontab
    crontab -l 2>/dev/null \
        | grep -v "${CRON_MARKER}" \
        | crontab -

    log_success "Cron job removed."
}

# ── Show cron status ────────────────────────────────────────
show_status() {
    echo -e "${BOLD}Current crontab for user: $(whoami)${RESET}"
    echo "──────────────────────────────────────────────────"

    if crontab -l 2>/dev/null | grep -q "${CRON_MARKER}"; then
        log_success "File Integrity Checker cron job is ACTIVE:"
        crontab -l 2>/dev/null | grep "${CRON_MARKER}"
    else
        log_warn "No File Integrity Checker cron job found."
    fi

    echo ""
    echo -e "${BOLD}All cron jobs:${RESET}"
    crontab -l 2>/dev/null || echo "  (no crontab for $(whoami))"
}

# ── Dry-run test ────────────────────────────────────────────
test_run() {
    log_info "Running integrity check now (test)..."
    echo ""

    local target_arg=""
    if [[ -n "${TARGET_DIR}" ]]; then
        target_arg="--target ${TARGET_DIR}"
    fi

    python3 "${CHECKER_PY}" --mode check ${target_arg}
    python3 "${REPORTER_PY}"

    log_success "Test run complete. Check logs/ and reports/ for output."
}

# ── Main ─────────────────────────────────────────────────────
main() {
    print_banner
    check_deps
    ensure_log_dir

    local action="${1:---install}"  # default action is install

    case "${action}" in
        --install) install_cron ;;
        --remove)  remove_cron  ;;
        --status)  show_status  ;;
        --test)    test_run     ;;
        --help)    usage        ;;
        *)
            log_error "Unknown option: ${action}"
            usage
            ;;
    esac
}

main "${1:-}"

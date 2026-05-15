#!/bin/bash
# ============================================================
# install_service.sh — Systemd Service Manager
# Target OS : Ubuntu 22.04+
# Purpose   : Install watcher.py as a systemd service so it
#             auto-starts on boot and runs in the background
# Usage     : sudo bash install_service.sh [install|remove|status|logs]
# ============================================================

set -euo pipefail

SERVICE_NAME="integrity-watcher"
SERVICE_FILE="/etc/systemd/system/${SERVICE_NAME}.service"

# ── Colours ──────────────────────────────────────────────────
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
MAGENTA='\033[0;35m'
BOLD='\033[1m'
RESET='\033[0m'

log_info()    { echo -e "${CYAN}[SERVICE]${RESET} $*"; }
log_success() { echo -e "${GREEN}[SERVICE]${RESET} $*"; }
log_warn()    { echo -e "${YELLOW}[SERVICE]${RESET} $*"; }
log_error()   { echo -e "${RED}[SERVICE]${RESET} $*" >&2; }

# ── Banner ───────────────────────────────────────────────────
echo -e "${BOLD}${MAGENTA}"
echo "┌─────────────────────────────────────────────────┐"
echo "│     File Integrity Checker — Service Manager    │"
echo "└─────────────────────────────────────────────────┘"
echo -e "${RESET}"

# ── Root check ───────────────────────────────────────────────
if [[ "$EUID" -ne 0 ]]; then
    log_error "Please run as root: sudo bash install_service.sh"
    exit 1
fi

# ── Paths ────────────────────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_FILE="${SCRIPT_DIR}/config.txt"
WATCHER_SCRIPT="${SCRIPT_DIR}/watcher.py"
PYTHON_BIN="$(command -v python3)"

# ── Detect real user (not root even under sudo) ───────────────
REAL_USER="${SUDO_USER:-}"
if [[ -z "${REAL_USER}" ]]; then
    REAL_USER=$(logname 2>/dev/null || who am i 2>/dev/null | awk '{print $1}' || echo "")
fi
if [[ -z "${REAL_USER}" || "${REAL_USER}" == "root" ]]; then
    log_warn "Could not detect a non-root user — defaulting to current user."
    REAL_USER=$(whoami)
fi

# Use getent to get the real home directory
REAL_HOME=$(getent passwd "${REAL_USER}" 2>/dev/null | cut -d: -f6 || echo "/home/${REAL_USER}")

# ── Read TARGET_DIR from config.txt ──────────────────────────
TARGET_DIR=""
if [[ -f "${CONFIG_FILE}" ]]; then
    TARGET_DIR=$(grep -E '^TARGET_DIR\s*=' "${CONFIG_FILE}" \
                 | sed 's/TARGET_DIR\s*=\s*//' | tr -d '"' | tr -d "'" | xargs 2>/dev/null || echo "")
fi
if [[ -z "${TARGET_DIR}" || ! -d "${TARGET_DIR}" ]]; then
    log_warn "TARGET_DIR not set or not found. Defaulting to ${REAL_HOME}/Desktop"
    TARGET_DIR="${REAL_HOME}/Desktop"
fi

# ── INSTALL ──────────────────────────────────────────────────
install_service() {
    log_info "Preparing to install: ${SERVICE_NAME}"
    log_info "  User      : ${REAL_USER}"
    log_info "  Home      : ${REAL_HOME}"
    log_info "  Watching  : ${TARGET_DIR}"
    log_info "  Script    : ${WATCHER_SCRIPT}"
    log_info "  Python    : ${PYTHON_BIN}"
    echo ""

    if [[ ! -f "${WATCHER_SCRIPT}" ]]; then
        log_error "watcher.py not found at: ${WATCHER_SCRIPT}"
        exit 1
    fi

    # Generate the service file dynamically
    cat > "${SERVICE_FILE}" <<EOF
[Unit]
Description=File Integrity Checker — Real-time Watcher
After=network.target local-fs.target
StartLimitIntervalSec=60
StartLimitBurst=3

[Service]
Type=simple
User=${REAL_USER}
WorkingDirectory=${SCRIPT_DIR}
ExecStart=${PYTHON_BIN} ${WATCHER_SCRIPT} --target ${TARGET_DIR}
Restart=on-failure
RestartSec=10s
StandardOutput=journal
StandardError=journal
SyslogIdentifier=integrity-watcher

[Install]
WantedBy=multi-user.target
EOF

    chmod 644 "${SERVICE_FILE}"
    log_success "Service file written → ${SERVICE_FILE}"

    systemctl daemon-reload
    log_success "systemd daemon reloaded."

    systemctl enable "${SERVICE_NAME}"
    log_success "Service enabled — will start automatically on every boot."

    systemctl start "${SERVICE_NAME}"
    log_success "Service started now!"

    echo ""
    echo -e "${BOLD}${GREEN}╔══════════════════════════════════════════════════╗"
    echo -e "║       Service Installed Successfully! ✔         ║"
    echo -e "╚══════════════════════════════════════════════════╝${RESET}"
    echo ""
    echo -e "  ${BOLD}Useful commands:${RESET}"
    echo -e "  ${CYAN}sudo systemctl status ${SERVICE_NAME}${RESET}      ← check if running"
    echo -e "  ${CYAN}sudo journalctl -fu ${SERVICE_NAME}${RESET}        ← live log stream"
    echo -e "  ${CYAN}sudo systemctl stop ${SERVICE_NAME}${RESET}        ← stop the watcher"
    echo -e "  ${CYAN}sudo systemctl restart ${SERVICE_NAME}${RESET}     ← restart"
    echo -e "  ${CYAN}sudo bash install_service.sh remove${RESET}        ← uninstall"
    echo ""
}

# ── REMOVE ───────────────────────────────────────────────────
remove_service() {
    log_info "Removing service: ${SERVICE_NAME}"

    systemctl stop    "${SERVICE_NAME}" 2>/dev/null || true
    systemctl disable "${SERVICE_NAME}" 2>/dev/null || true

    if [[ -f "${SERVICE_FILE}" ]]; then
        rm -f "${SERVICE_FILE}"
        log_success "Service file deleted."
    else
        log_warn "Service file not found — already removed?"
    fi

    systemctl daemon-reload
    log_success "Service ${SERVICE_NAME} fully removed."
    echo ""
}

# ── STATUS ───────────────────────────────────────────────────
show_status() {
    echo -e "${BOLD}Service: ${SERVICE_NAME}${RESET}"
    echo ""
    systemctl status "${SERVICE_NAME}" --no-pager || true
    echo ""
}

# ── LOGS ─────────────────────────────────────────────────────
show_logs() {
    log_info "Showing live logs — press Ctrl+C to exit."
    echo ""
    journalctl -fu "${SERVICE_NAME}" --no-pager
}

# ── Argument dispatch ─────────────────────────────────────────
ACTION="${1:-install}"

case "${ACTION}" in
    install) install_service ;;
    remove)  remove_service  ;;
    status)  show_status     ;;
    logs)    show_logs       ;;
    *)
        echo -e "Usage: ${BOLD}sudo bash install_service.sh${RESET} [install|remove|status|logs]"
        echo ""
        echo "  install   Install and start the watcher as a systemd service"
        echo "  remove    Stop, disable and delete the service"
        echo "  status    Show current service status"
        echo "  logs      Stream live service logs (Ctrl+C to stop)"
        echo ""
        exit 1
        ;;
esac

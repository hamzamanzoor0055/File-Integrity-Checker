#!/bin/bash
# ============================================================
# setup.sh — File Integrity Checker Setup Script
# Target OS : Ubuntu 22.04+ / 24.04+ / 26.04+
# Purpose   : Install Python3, pip, and all required libraries
# Usage     : sudo bash setup.sh
# ============================================================

set -e  # Exit immediately on any error

# ── Colour helpers ──────────────────────────────────────────
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
BOLD='\033[1m'
RESET='\033[0m'

log_info()    { echo -e "${CYAN}[INFO]${RESET}  $*"; }
log_success() { echo -e "${GREEN}[OK]${RESET}    $*"; }
log_warn()    { echo -e "${YELLOW}[WARN]${RESET}  $*"; }
log_error()   { echo -e "${RED}[ERROR]${RESET} $*"; }

# ── Banner ──────────────────────────────────────────────────
echo -e "${BOLD}${CYAN}"
echo "╔══════════════════════════════════════════════════╗"
echo "║        File Integrity Checker — Setup            ║"
echo "║     Ubuntu 22.04 / 24.04 / 26.04  |  Python 3   ║"
echo "╚══════════════════════════════════════════════════╝"
echo -e "${RESET}"

# ── Root check ──────────────────────────────────────────────
if [[ "$EUID" -ne 0 ]]; then
    log_error "Please run this script as root: sudo bash setup.sh"
    exit 1
fi

# ── OS check ────────────────────────────────────────────────
if ! grep -q "Ubuntu" /etc/os-release 2>/dev/null; then
    log_warn "This script is designed for Ubuntu 22.04+. Proceeding anyway..."
else
    UBUNTU_VERSION=$(grep VERSION_ID /etc/os-release | cut -d '"' -f2)
    log_info "Detected Ubuntu ${UBUNTU_VERSION}"
fi

# ── Step 1: Update package list ─────────────────────────────
log_info "Updating apt package list..."
apt update -y && log_success "Package list updated."

# ── Step 2: Install Python3 and pip ────────────────────────
log_info "Installing Python3 and pip..."
apt install -y python3 python3-pip python3-venv && \
    log_success "Python3 $(python3 --version) and pip installed."

# ── Step 3: Install system utilities ───────────────────────
log_info "Installing system utilities (cron, curl, jq)..."
apt install -y cron curl jq && log_success "System utilities installed."

# ── Step 4: Install Python libraries ───────────────────────
# Ubuntu 24.04+ (PEP 668) blocks pip3 from installing system-wide.
# Strategy: try apt packages first (safest), then --break-system-packages.
log_info "Installing Python libraries: colorama, watchdog..."

# Try installing via apt (available as packaged versions on newer Ubuntu)
if apt install -y python3-colorama 2>/dev/null; then
    log_success "colorama installed via apt."
else
    log_warn "apt install colorama failed — trying pip3..."
    pip3 install --break-system-packages colorama 2>/dev/null || \
    pip3 install colorama 2>/dev/null || \
    log_warn "colorama install failed — will use fallback (no colour output)."
fi

# watchdog is not always in apt, so we prefer pip3 with break-system-packages
if apt install -y python3-watchdog 2>/dev/null; then
    log_success "watchdog installed via apt."
else
    log_warn "apt install watchdog failed — trying pip3..."
    pip3 install --break-system-packages watchdog 2>/dev/null || \
    pip3 install watchdog 2>/dev/null || { \
        log_error "watchdog install failed."
        log_error "Try manually: pip3 install --break-system-packages watchdog"
        exit 1; }
fi

log_success "Python libraries installed."

# ── Step 5: Create project directories ─────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
log_info "Creating project directories in: ${SCRIPT_DIR}"

mkdir -p "${SCRIPT_DIR}/database"
mkdir -p "${SCRIPT_DIR}/reports"
mkdir -p "${SCRIPT_DIR}/logs"

# Create empty fingerprints file if it doesn't exist
if [[ ! -f "${SCRIPT_DIR}/database/fingerprints.json" ]]; then
    echo "{}" > "${SCRIPT_DIR}/database/fingerprints.json"
    log_success "Created database/fingerprints.json"
fi

# ── Step 6: Make all scripts executable ────────────────────
log_info "Setting execute permissions on all shell scripts..."
chmod +x "${SCRIPT_DIR}/setup.sh"
chmod +x "${SCRIPT_DIR}/scanner.sh"
chmod +x "${SCRIPT_DIR}/cron.sh"
chmod +x "${SCRIPT_DIR}/install_service.sh"
log_success "Permissions set."

# ── Step 7: Enable cron service ────────────────────────────
log_info "Enabling cron service..."
systemctl enable cron 2>/dev/null || true
systemctl start  cron 2>/dev/null || true
log_success "Cron service is active."

# ── Done ────────────────────────────────────────────────────
echo ""
echo -e "${BOLD}${GREEN}╔══════════════════════════════════════════════════╗"
echo -e "║          Setup Completed Successfully!           ║"
echo -e "╚══════════════════════════════════════════════════╝${RESET}"
echo ""
echo -e "  ${BOLD}Quick Start:${RESET}"
echo -e "  1. Edit ${CYAN}config.txt${RESET} to set your target directory"
echo -e "  2. Run ${CYAN}bash scanner.sh${RESET} to take initial snapshot"
echo -e "  3. Run ${CYAN}python3 checker.py${RESET} to check for changes"
echo -e "  4. Run ${CYAN}python3 watcher.py${RESET} for real-time monitoring"
echo -e "  5. Run ${CYAN}bash cron.sh${RESET} to schedule nightly checks"
echo ""

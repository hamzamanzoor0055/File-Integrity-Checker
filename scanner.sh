#!/bin/bash
# ============================================================
# scanner.sh — File Scanner for Integrity Checker
# Target OS : Ubuntu 22.04+
# Purpose   : Use Linux `find` to list all files in a given
#             directory and pass them to checker.py
# Usage     : bash scanner.sh [directory] [mode]
#             mode: --scan (default) | --check | --report
# ============================================================

set -euo pipefail

# ── Colour helpers ──────────────────────────────────────────
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
MAGENTA='\033[0;35m'
BOLD='\033[1m'
RESET='\033[0m'

log_info()    { echo -e "${CYAN}[SCANNER]${RESET} $*"; }
log_success() { echo -e "${GREEN}[SCANNER]${RESET} $*"; }
log_warn()    { echo -e "${YELLOW}[SCANNER]${RESET} $*"; }
log_error()   { echo -e "${RED}[SCANNER]${RESET} $*" >&2; }

# ── Determine script's own directory ───────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_FILE="${SCRIPT_DIR}/config.txt"
LOG_DIR="${SCRIPT_DIR}/logs"
LOG_FILE="${LOG_DIR}/scanner_$(date +%Y%m%d).log"

mkdir -p "${LOG_DIR}" 2>/dev/null || true
touch "${LOG_FILE}" 2>/dev/null || LOG_FILE="/dev/null"

# ── Load config or use CLI argument ───────────────────────
load_target_dir() {
    local cli_dir="${1:-}"
    if [[ -n "${cli_dir}" && -d "${cli_dir}" ]]; then
        echo "${cli_dir}"
        return
    fi

    if [[ -f "${CONFIG_FILE}" ]]; then
        local dir
        dir=$(grep -E '^TARGET_DIR\s*=' "${CONFIG_FILE}" \
              | sed 's/TARGET_DIR\s*=\s*//' | tr -d '"' | tr -d "'" | xargs)
        if [[ -n "${dir}" && -d "${dir}" ]]; then
            echo "${dir}"
            return
        fi
    fi

    echo ""
}

# ── Banner ──────────────────────────────────────────────────
print_banner() {
    echo -e "${BOLD}${MAGENTA}"
    echo "┌─────────────────────────────────────────────────┐"
    echo "│         File Integrity Checker — Scanner        │"
    echo "└─────────────────────────────────────────────────┘"
    echo -e "${RESET}"
}

# ── Usage ───────────────────────────────────────────────────
usage() {
    echo -e "Usage: ${BOLD}bash scanner.sh${RESET} [OPTIONS]"
    echo ""
    echo "Options:"
    echo "  --config      Interactively choose the directory to monitor"
    echo "  --scan        Take a fresh baseline snapshot  (default)"
    echo "  --check       Compare current state to baseline"
    echo "  --report      Generate HTML report after checking"
    echo "  --watch       Start real-time watcher"
    echo "  --help        Show this message"
    echo ""
    echo "  [directory]   You can also pass a path directly (one-time override)"
    echo ""
    echo "Examples:"
    echo "  bash scanner.sh --config             # interactive directory picker"
    echo "  bash scanner.sh --scan               # scan directory from config"
    echo "  bash scanner.sh --check              # check for changes"
    echo "  bash scanner.sh --check --report     # check + HTML report"
    echo "  bash scanner.sh /etc --check         # one-time override"
    exit 0
}

# ── Interactive directory picker ────────────────────────────
config_wizard() {
    echo ""
    echo -e "${BOLD}${MAGENTA}┌─────────────────────────────────────────────────┐"
    echo    "│        Directory Configuration Wizard           │"
    echo -e "└─────────────────────────────────────────────────┘${RESET}"
    echo ""

    # Show current setting
    local current_dir
    current_dir=$(grep -E '^TARGET_DIR\s*=' "${CONFIG_FILE}" \
                  | sed 's/TARGET_DIR\s*=\s*//' | tr -d '"' | tr -d "'" | xargs 2>/dev/null || echo "not set")
    echo -e "  Current directory : ${CYAN}${current_dir}${RESET}"
    echo ""

    # Reliably detect the real logged-in user's home, even under sudo
    local real_user="${SUDO_USER:-}"
    if [[ -z "${real_user}" ]]; then
        real_user=$(logname 2>/dev/null || who am i 2>/dev/null | awk '{print $1}' || whoami)
    fi
    # Use getent to look up the canonical home directory from /etc/passwd
    local home_dir
    home_dir=$(getent passwd "${real_user}" 2>/dev/null | cut -d: -f6)
    # Fallback chain if getent fails
    if [[ -z "${home_dir}" || ! -d "${home_dir}" ]]; then
        home_dir="/home/${real_user}"
    fi
    if [[ ! -d "${home_dir}" ]]; then
        home_dir="${HOME}"
    fi

    echo -e "  ${BOLD}Choose a directory to monitor:${RESET}"
    echo ""
    echo -e "  ${BOLD}[1]${RESET}  Home folder          → ${CYAN}${home_dir}${RESET}"
    echo -e "  ${BOLD}[2]${RESET}  Desktop              → ${CYAN}${home_dir}/Desktop${RESET}"
    echo -e "  ${BOLD}[3]${RESET}  Documents            → ${CYAN}${home_dir}/Documents${RESET}"
    echo -e "  ${BOLD}[4]${RESET}  Downloads            → ${CYAN}${home_dir}/Downloads${RESET}"
    echo -e "  ${BOLD}[5]${RESET}  Website files        → ${CYAN}/var/www/html${RESET}"
    echo -e "  ${BOLD}[6]${RESET}  System config        → ${CYAN}/etc${RESET}"
    echo -e "  ${BOLD}[7]${RESET}  Enter a custom path"
    echo -e "  ${BOLD}[0]${RESET}  Cancel (keep current)"
    echo ""

    local choice
    local base_dir=""
    while true; do
        echo -ne "  ${BOLD}Enter your choice [0-7]: ${RESET}"
        read -r choice

        case "${choice}" in
            1) base_dir="${home_dir}" ;;
            2) base_dir="${home_dir}/Desktop" ;;
            3) base_dir="${home_dir}/Documents" ;;
            4) base_dir="${home_dir}/Downloads" ;;
            5) base_dir="/var/www/html" ;;
            6) base_dir="/etc" ;;
            7)
                echo -ne "  ${BOLD}Enter full path: ${RESET}"
                read -r base_dir
                # Expand ~ to the real home dir
                base_dir="${base_dir/#\~/${home_dir}}"
                ;;
            0)
                echo -e "  ${YELLOW}Cancelled. No changes made.${RESET}"
                echo ""
                exit 0
                ;;
            *)
                echo -e "  ${RED}Invalid choice. Please enter a number between 0 and 7.${RESET}"
                continue
                ;;
        esac

        # Validate the chosen directory actually exists
        if [[ ! -d "${base_dir}" ]]; then
            echo -e "  ${RED}✘  Directory not found: ${base_dir}${RESET}"
            echo -e "  ${YELLOW}Please choose a different option.${RESET}"
            echo ""
            continue   # ← go back to the menu, don't fall through
        fi

        # Write the new TARGET_DIR into config.txt
        if grep -qE '^TARGET_DIR\s*=' "${CONFIG_FILE}" 2>/dev/null; then
            sed -i "s|^TARGET_DIR\s*=.*|TARGET_DIR = ${base_dir}|" "${CONFIG_FILE}"
        else
            echo "TARGET_DIR = ${base_dir}" >> "${CONFIG_FILE}"
        fi

        echo ""
        echo -e "  ${GREEN}${BOLD}✔  Directory saved successfully!${RESET}"
        echo -e "  ${BOLD}Monitoring:${RESET} ${CYAN}${selected_dir}${RESET}"
        echo ""
        echo -e "  ${BOLD}Next steps:${RESET}"
        echo -e "    bash scanner.sh ${GREEN}--scan${RESET}   ← take a baseline snapshot"
        echo -e "    bash scanner.sh ${YELLOW}--check${RESET}  ← detect changes"
        echo ""
        break
    done
}

# ── Dependency check ────────────────────────────────────────
check_deps() {
    local missing=()
    for cmd in python3 find; do
        command -v "${cmd}" &>/dev/null || missing+=("${cmd}")
    done
    if [[ ${#missing[@]} -gt 0 ]]; then
        log_error "Missing dependencies: ${missing[*]}"
        log_error "Run: sudo bash setup.sh"
        exit 1
    fi

    # Check Python libraries
    python3 -c "import colorama, hashlib, json" 2>/dev/null || {
        log_error "Required Python libraries missing. Run: sudo bash setup.sh"
        exit 1
    }
}

# ── Collect files via `find` ────────────────────────────────
collect_files() {
    local target_dir="$1"
    local file_list_path="$2"

    log_info "Scanning directory: ${BOLD}${target_dir}${RESET}"
    log_info "Collecting all regular files..."

    # Use find: regular files only, skip permission-denied silently
    find "${target_dir}" -type f \
        ! -path "*/\.*"           \
        2>/dev/null               \
        > "${file_list_path}"

    local count
    count=$(wc -l < "${file_list_path}")
    log_success "Found ${BOLD}${count}${RESET} files."
    echo "${count}"
}

# ── Display file stats ──────────────────────────────────────
display_stats() {
    local target_dir="$1"
    local file_list_path="$2"

    local total_files
    total_files=$(wc -l < "${file_list_path}")

    local total_size
    total_size=$(find "${target_dir}" -type f 2>/dev/null \
                 -exec du -cb {} + 2>/dev/null \
                 | tail -1 | awk '{print $1}' || echo "0")
    local readable_size
    readable_size=$(numfmt --to=iec-i --suffix=B "${total_size}" 2>/dev/null \
                    || echo "${total_size} bytes")

    local dir_count
    dir_count=$(find "${target_dir}" -type d 2>/dev/null | wc -l)

    echo ""
    echo -e "${BOLD}  ── Scan Summary ──────────────────────────────────────${RESET}"
    echo -e "  📁 Target Directory : ${CYAN}${target_dir}${RESET}"
    echo -e "  📄 Total Files      : ${BOLD}${total_files}${RESET}"
    echo -e "  📂 Subdirectories   : ${BOLD}${dir_count}${RESET}"
    echo -e "  💾 Total Size       : ${BOLD}${readable_size}${RESET}"
    echo -e "  🕐 Scan Time        : ${BOLD}$(date '+%Y-%m-%d %H:%M:%S')${RESET}"
    echo ""
}

# ── Main logic ──────────────────────────────────────────────
main() {
    print_banner
    check_deps

    # Parse arguments
    local target_dir_arg=""
    local mode="--scan"
    local generate_report=false

    for arg in "$@"; do
        case "${arg}" in
            --help)    usage ;;
            --config)  config_wizard; exit 0 ;;
            --scan)    mode="--scan" ;;
            --check)   mode="--check" ;;
            --report)  generate_report=true ;;
            --watch)   mode="--watch" ;;
            -*)
                log_warn "Unknown option: ${arg}"
                ;;
            *)
                # Treat as directory path
                target_dir_arg="${arg}"
                ;;
        esac
    done

    # Resolve target directory
    TARGET_DIR=$(load_target_dir "${target_dir_arg}")
    if [[ -z "${TARGET_DIR}" ]]; then
        log_error "No valid target directory found."
        log_error "Pass a directory as argument or set TARGET_DIR in config.txt"
        exit 1
    fi

    # Temporary file list
    local tmp_file_list
    tmp_file_list=$(mktemp /tmp/integrity_files_XXXX.txt)
    trap 'rm -f "${tmp_file_list:-}"' EXIT

    # Collect files
    collect_files "${TARGET_DIR}" "${tmp_file_list}"
    display_stats  "${TARGET_DIR}" "${tmp_file_list}"

    # ── Dispatch to Python based on mode ─────────────────────
    case "${mode}" in
        --scan)
            log_info "Mode: ${BOLD}SCAN${RESET} — building baseline fingerprints..."
            python3 "${SCRIPT_DIR}/checker.py" \
                --mode scan \
                --target "${TARGET_DIR}" \
                --filelist "${tmp_file_list}" \
                2>&1 | tee -a "${LOG_FILE}" || true
            ;;

        --check)
            log_info "Mode: ${BOLD}CHECK${RESET} — comparing against baseline..."
            python3 "${SCRIPT_DIR}/checker.py" \
                --mode check \
                --target "${TARGET_DIR}" \
                --filelist "${tmp_file_list}" \
                2>&1 | tee -a "${LOG_FILE}" || true

            if [[ "${generate_report}" == true ]]; then
                log_info "Generating HTML report..."
                python3 "${SCRIPT_DIR}/reporter.py" \
                    2>&1 | tee -a "${LOG_FILE}" || true
            fi

            # ── Send email alert if enabled in config.txt ──────
            if [[ -f "${SCRIPT_DIR}/mailer.py" ]]; then
                log_info "Checking email alert settings..."
                python3 "${SCRIPT_DIR}/mailer.py" \
                    2>&1 | tee -a "${LOG_FILE}" || true
            fi
            ;;

        --watch)
            log_info "Mode: ${BOLD}WATCH${RESET} — starting real-time monitor..."
            python3 "${SCRIPT_DIR}/watcher.py" \
                --target "${TARGET_DIR}" \
                2>&1 | tee -a "${LOG_FILE}" || true
            ;;
    esac

    log_success "Scanner finished. Log saved to: ${LOG_FILE}"
}

main "$@"

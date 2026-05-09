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

mkdir -p "${LOG_DIR}"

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
    echo "  [directory]   Target directory to scan (overrides config.txt)"
    echo "  --scan        Take a fresh baseline snapshot  (default)"
    echo "  --check       Compare current state to baseline"
    echo "  --report      Generate HTML report after checking"
    echo "  --watch       Start real-time watcher"
    echo "  --help        Show this message"
    echo ""
    echo "Examples:"
    echo "  bash scanner.sh /var/www --scan"
    echo "  bash scanner.sh --check"
    echo "  bash scanner.sh /etc --check --report"
    exit 0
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
                2>&1 | tee -a "${LOG_FILE}"
            ;;

        --check)
            log_info "Mode: ${BOLD}CHECK${RESET} — comparing against baseline..."
            python3 "${SCRIPT_DIR}/checker.py" \
                --mode check \
                --target "${TARGET_DIR}" \
                --filelist "${tmp_file_list}" \
                2>&1 | tee -a "${LOG_FILE}"

            if [[ "${generate_report}" == true ]]; then
                log_info "Generating HTML report..."
                python3 "${SCRIPT_DIR}/reporter.py" \
                    2>&1 | tee -a "${LOG_FILE}"
            fi
            ;;

        --watch)
            log_info "Mode: ${BOLD}WATCH${RESET} — starting real-time monitor..."
            python3 "${SCRIPT_DIR}/watcher.py" \
                --target "${TARGET_DIR}" \
                2>&1 | tee -a "${LOG_FILE}"
            ;;
    esac

    log_success "Scanner finished. Log saved to: ${LOG_FILE}"
}

main "$@"

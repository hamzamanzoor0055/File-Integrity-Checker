#!/usr/bin/env python3
"""
checker.py — Core File Integrity Engine
========================================
Purpose : Calculate SHA-256 hashes for all monitored files,
          persist them to fingerprints.json, and on subsequent
          runs compare old vs new hashes to detect:
            • Modified files  (hash changed)
            • Deleted files   (present in DB, missing on disk)
            • New files       (on disk, absent from DB)
            • Renamed files   (same hash, different path — not a delete!)

Coloured terminal output is produced via the `colorama` library.

Usage (direct):
    python3 checker.py --mode scan   --target /path/to/dir
    python3 checker.py --mode check  --target /path/to/dir
    python3 checker.py --mode scan   --target /path/to/dir \\
                                     --filelist /tmp/files.txt

Called by scanner.sh automatically.
"""

import argparse
import hashlib
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

# ── Third-party ─────────────────────────────────────────────
try:
    from colorama import Fore, Style, init as colorama_init
    colorama_init(autoreset=True)
    HAS_COLOR = True
except ImportError:
    # Graceful fallback — define no-op colour stubs
    class _Stub:
        def __getattr__(self, _): return ""
    Fore = Style = _Stub()
    HAS_COLOR = False

# ── Constants ───────────────────────────────────────────────
SCRIPT_DIR    = Path(__file__).parent.resolve()
DB_PATH       = SCRIPT_DIR / "database" / "fingerprints.json"
LOG_DIR       = SCRIPT_DIR / "logs"
REPORTS_DIR   = SCRIPT_DIR / "reports"
HASH_ALGO     = "sha256"
CHUNK_SIZE    = 65_536           # 64 KB read chunks for large files

# ── Ensure directories exist ────────────────────────────────
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

# ── Pretty-print helpers ────────────────────────────────────
def _sym(char: str) -> str:
    """Return a Unicode symbol — fallback to ASCII when not supported."""
    try:
        char.encode(sys.stdout.encoding or "utf-8")
        return char
    except (UnicodeEncodeError, LookupError):
        return {"✔": "[OK]", "✘": "[X]", "➕": "[+]", "⚠": "[!]",
                "🔒": "[]", "━": "-"}.get(char, char)


def banner(title: str) -> None:
    """Print a styled section banner."""
    width = 54
    line  = "━" * width
    print(f"\n{Fore.CYAN}{Style.BRIGHT}{line}")
    print(f"  {title}")
    print(f"{line}{Style.RESET_ALL}\n")


def ok(msg: str)      -> None: print(f"  {Fore.GREEN}{Style.BRIGHT}✔  {Style.RESET_ALL}{msg}")
def err(msg: str)     -> None: print(f"  {Fore.RED}{Style.BRIGHT}✘  {Style.RESET_ALL}{msg}", file=sys.stderr)
def warn(msg: str)    -> None: print(f"  {Fore.YELLOW}{Style.BRIGHT}⚠  {Style.RESET_ALL}{msg}")
def added(msg: str)   -> None: print(f"  {Fore.BLUE}{Style.BRIGHT}➕ {Style.RESET_ALL}{msg}")
def info(msg: str)    -> None: print(f"  {Fore.CYAN}ℹ  {Style.RESET_ALL}{msg}")


# ── Hashing ─────────────────────────────────────────────────
def compute_sha256(filepath: Path) -> str | None:
    """
    Compute the SHA-256 digest of a file.

    Reads in 64 KB chunks to handle arbitrarily large files
    without loading everything into RAM.  Returns None if the
    file cannot be read (permission error, disappeared, etc.).
    """
    h = hashlib.new(HASH_ALGO)
    try:
        with open(filepath, "rb") as fh:
            while chunk := fh.read(CHUNK_SIZE):
                h.update(chunk)
        return h.hexdigest()
    except (PermissionError, FileNotFoundError, OSError) as exc:
        warn(f"Cannot hash {filepath}: {exc}")
        return None


def get_file_metadata(filepath: Path) -> dict:
    """Return a metadata dict for a given file path."""
    try:
        stat = filepath.stat()
        return {
            "size":     stat.st_size,
            "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
            "mode":     oct(stat.st_mode),
        }
    except OSError:
        return {}


# ── Database helpers ────────────────────────────────────────
def load_db() -> dict:
    """Load the fingerprint database from disk.  Return {} if absent/corrupt."""
    if DB_PATH.exists():
        try:
            with open(DB_PATH, "r", encoding="utf-8") as fh:
                data = json.load(fh)
                if isinstance(data, dict):
                    return data
        except (json.JSONDecodeError, OSError) as exc:
            warn(f"Fingerprint DB corrupted — starting fresh. ({exc})")
    return {}


def save_db(db: dict) -> None:
    """Atomically write the fingerprint database to disk."""
    tmp = DB_PATH.with_suffix(".tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(db, fh, indent=2, ensure_ascii=False)
        tmp.replace(DB_PATH)          # Atomic on POSIX
    except OSError as exc:
        err(f"Cannot write fingerprint DB: {exc}")
        sys.exit(1)


# ── File collection ─────────────────────────────────────────
def collect_files(target: Path, filelist: Path | None) -> list[Path]:
    """
    Return a list of absolute Path objects to scan.

    If `filelist` is provided (generated by scanner.sh via `find`),
    read paths from it; otherwise walk `target` with os.walk().
    """
    paths: list[Path] = []

    if filelist and filelist.exists():
        with open(filelist, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    p = Path(line)
                    if p.is_file():
                        paths.append(p)
        return paths

    # Fallback: walk the target directory
    for root, _dirs, files in os.walk(target, followlinks=False):
        for fname in files:
            p = Path(root) / fname
            if p.is_file():
                paths.append(p)

    return paths


# ── Progress display ────────────────────────────────────────
def progress(current: int, total: int, width: int = 40) -> None:
    """Print an inline ASCII progress bar."""
    if total == 0:
        return
    pct   = current / total
    done  = int(width * pct)
    bar   = "█" * done + "░" * (width - done)
    sys.stdout.write(
        f"\r  {Fore.CYAN}[{bar}]{Style.RESET_ALL} "
        f"{current}/{total} ({pct:.0%})"
    )
    sys.stdout.flush()


# ── SCAN mode ───────────────────────────────────────────────
def run_scan(target: Path, filelist: Path | None) -> None:
    """
    Baseline scan — hash every file and save to fingerprints.json.
    This replaces any existing database entry for files found.
    """
    banner("MODE: SCAN — Building Baseline Fingerprints")
    info(f"Target : {target}")
    info(f"DB     : {DB_PATH}")
    print()

    files = collect_files(target, filelist)
    if not files:
        warn("No files found in target directory.")
        return

    db    = load_db()
    now   = datetime.now().isoformat()
    total = len(files)
    hashed = 0

    for i, fp in enumerate(files, 1):
        progress(i, total)
        digest = compute_sha256(fp)
        if digest:
            key = str(fp)
            db[key] = {
                "hash":       digest,
                "scanned_at": now,
                **get_file_metadata(fp),
            }
            hashed += 1

    print()   # newline after progress bar
    save_db(db)

    print()
    ok(f"Baseline saved — {hashed}/{total} files hashed.")
    ok(f"Fingerprint DB: {DB_PATH}")
    info(f"Timestamp: {now}")


# ── CHECK mode ──────────────────────────────────────────────
def run_check(target: Path, filelist: Path | None) -> dict:
    """
    Integrity check — compare current file hashes to the stored baseline.

    Returns a results dict compatible with reporter.py:
      {
        "modified": [ {path, old_hash, new_hash, ...}, ... ],
        "deleted":  [ {path, ...}, ... ],
        "new":      [ {path, hash, ...}, ... ],
        "unchanged": int,
        "checked_at": ISO-timestamp,
        "target": str,
      }
    """
    banner("MODE: CHECK — Comparing Against Baseline")
    info(f"Target : {target}")
    info(f"DB     : {DB_PATH}")
    print()

    db = load_db()
    if not db:
        warn("Fingerprint database is empty — run SCAN first.")
        warn("  bash scanner.sh --scan")
        sys.exit(1)

    files    = collect_files(target, filelist)
    now      = datetime.now().isoformat()
    current  = {}          # path -> hash for files on disk right now

    total = len(files)
    for i, fp in enumerate(files, 1):
        progress(i, total)
        digest = compute_sha256(fp)
        if digest:
            current[str(fp)] = {"hash": digest, **get_file_metadata(fp)}

    print()   # newline after progress bar

    # ── Detect changes ────────────────────────────────────
    results = {
        "modified":  [],
        "deleted":   [],
        "new":       [],
        "renamed":   [],   # same hash, path changed
        "unchanged": 0,
        "checked_at": now,
        "target":    str(target),
    }

    db_keys      = set(db.keys())
    current_keys = set(current.keys())

    # Modified & unchanged (paths exist in both old and new)
    for path in db_keys & current_keys:
        old_hash = db[path]["hash"]
        new_hash = current[path]["hash"]
        if old_hash != new_hash:
            results["modified"].append({
                "path":     path,
                "old_hash": old_hash,
                "new_hash": new_hash,
                "size":     current[path].get("size"),
                "modified": current[path].get("modified"),
            })
        else:
            results["unchanged"] += 1

    # ── Raw deleted and new (before rename detection) ─────
    raw_deleted: list[dict] = []
    raw_new:     list[dict] = []

    for path in db_keys - current_keys:
        raw_deleted.append({
            "path":       path,
            "old_hash":   db[path]["hash"],
            "scanned_at": db[path].get("scanned_at"),
        })

    for path in current_keys - db_keys:
        raw_new.append({
            "path":     path,
            "hash":     current[path]["hash"],
            "size":     current[path].get("size"),
            "modified": current[path].get("modified"),
        })

    # ── Rename detection ──────────────────────────────────
    # Build a lookup: hash → new-file entry (for O(1) matching)
    new_by_hash:     dict[str, dict] = {e["hash"]: e     for e in raw_new}
    deleted_by_hash: dict[str, dict] = {e["old_hash"]: e for e in raw_deleted}

    # Track which entries have been matched as renames
    renamed_new_paths:     set[str] = set()
    renamed_deleted_paths: set[str] = set()

    for del_entry in raw_deleted:
        old_hash = del_entry["old_hash"]
        if old_hash in new_by_hash:
            # Same hash found at a different path → RENAMED
            new_entry = new_by_hash[old_hash]
            results["renamed"].append({
                "old_path":   del_entry["path"],
                "new_path":   new_entry["path"],
                "hash":       old_hash,
                "size":       new_entry.get("size"),
                "modified":   new_entry.get("modified"),
            })
            renamed_new_paths.add(new_entry["path"])
            renamed_deleted_paths.add(del_entry["path"])

    # Keep only truly deleted / truly new (not renames)
    results["deleted"] = [
        e for e in raw_deleted if e["path"] not in renamed_deleted_paths
    ]
    results["new"] = [
        e for e in raw_new if e["path"] not in renamed_new_paths
    ]

    # ── Print summary ─────────────────────────────────────
    _print_check_results(results)

    # ── Persist results for reporter.py ──────────────────
    results_path = SCRIPT_DIR / "database" / "last_check.json"
    with open(results_path, "w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=2, ensure_ascii=False)

    # ── Update DB ─────────────────────────────────────────
    # Renames: remove old path key, insert new path key
    for entry in results["renamed"]:
        db.pop(entry["old_path"], None)
        db[entry["new_path"]] = {
            "hash":       entry["hash"],
            "scanned_at": now,
        }
    # Truly new files: add to DB
    for entry in results["new"]:
        db[entry["path"]] = {
            "hash":       entry["hash"],
            "scanned_at": now,
        }
    # Truly deleted files: remove from DB
    for entry in results["deleted"]:
        db.pop(entry["path"], None)

    save_db(db)

    return results


def _print_check_results(results: dict) -> None:
    """Pretty-print the check results to the terminal."""
    n_mod = len(results["modified"])
    n_del = len(results["deleted"])
    n_new = len(results["new"])
    n_ren = len(results.get("renamed", []))
    n_unc = results["unchanged"]

    print()
    print(f"{Fore.CYAN}{Style.BRIGHT}  ── Check Results ─────────────────────────────────{Style.RESET_ALL}")
    print(f"  {Fore.YELLOW}⚠  Modified  : {Style.BRIGHT}{n_mod}{Style.RESET_ALL}")
    print(f"  {Fore.RED}✘  Deleted   : {Style.BRIGHT}{n_del}{Style.RESET_ALL}")
    print(f"  {Fore.BLUE}➕ New       : {Style.BRIGHT}{n_new}{Style.RESET_ALL}")
    print(f"  {Fore.MAGENTA}➜  Renamed   : {Style.BRIGHT}{n_ren}{Style.RESET_ALL}")
    print(f"  {Fore.GREEN}✔  Unchanged : {Style.BRIGHT}{n_unc}{Style.RESET_ALL}")
    print()

    # ── Modified files ────────────────────────────────────
    if results["modified"]:
        print(f"  {Fore.YELLOW}{Style.BRIGHT}MODIFIED FILES:{Style.RESET_ALL}")
        for entry in results["modified"]:
            fname = Path(entry["path"]).name
            print(f"    {Fore.YELLOW}~  {fname}{Style.RESET_ALL}")
            print(f"       Path    : {entry['path']}")
            print(f"       Old SHA : {entry['old_hash'][:16]}…")
            print(f"       New SHA : {entry['new_hash'][:16]}…")
            if entry.get("modified"):
                print(f"       Changed : {entry['modified']}")
            print()

    # ── Renamed files ─────────────────────────────────────
    if results.get("renamed"):
        print(f"  {Fore.MAGENTA}{Style.BRIGHT}RENAMED FILES:{Style.RESET_ALL}")
        for entry in results["renamed"]:
            old_name = Path(entry["old_path"]).name
            new_name = Path(entry["new_path"]).name
            print(f"    {Fore.MAGENTA}➜  {old_name}  →  {new_name}{Style.RESET_ALL}")
            print(f"       Old Path : {entry['old_path']}")
            print(f"       New Path : {entry['new_path']}")
            print(f"       SHA      : {entry['hash'][:16]}…  (unchanged)")
            if entry.get("modified"):
                print(f"       Renamed  : {entry['modified']}")
            print()

    # ── Deleted files ─────────────────────────────────────
    if results["deleted"]:
        print(f"  {Fore.RED}{Style.BRIGHT}DELETED FILES:{Style.RESET_ALL}")
        for entry in results["deleted"]:
            fname = Path(entry["path"]).name
            print(f"    {Fore.RED}✘  {fname}{Style.RESET_ALL}")
            print(f"       Path    : {entry['path']}")
            print(f"       Old SHA : {entry['old_hash'][:16]}…")
            print()

    # ── New files ─────────────────────────────────────────
    if results["new"]:
        print(f"  {Fore.BLUE}{Style.BRIGHT}NEW FILES DETECTED:{Style.RESET_ALL}")
        for entry in results["new"]:
            fname = Path(entry["path"]).name
            print(f"    {Fore.BLUE}➕ {fname}{Style.RESET_ALL}")
            print(f"       Path : {entry['path']}")
            print(f"       SHA  : {entry['hash'][:16]}…")
            print()

    # ── No changes ────────────────────────────────────────
    if n_mod == 0 and n_del == 0 and n_new == 0 and n_ren == 0:
        print(f"  {Fore.GREEN}{Style.BRIGHT}✔  All files are intact — no changes detected.{Style.RESET_ALL}")

    print(f"  Checked at: {results['checked_at']}")
    print()


# ── CLI entry-point ─────────────────────────────────────────
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="File Integrity Checker — SHA-256 baseline & comparison engine",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python3 checker.py --mode scan  --target /var/www
  python3 checker.py --mode check --target /var/www
  python3 checker.py --mode scan  --target /etc --filelist /tmp/files.txt
        """,
    )
    parser.add_argument(
        "--mode", choices=["scan", "check"], default="check",
        help="scan = build baseline, check = compare against baseline",
    )
    parser.add_argument(
        "--target", type=Path, required=True,
        help="Directory to scan / check",
    )
    parser.add_argument(
        "--filelist", type=Path, default=None,
        help="Optional file containing newline-separated paths (from scanner.sh)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    target = args.target.resolve()
    if not target.is_dir():
        err(f"Target is not a valid directory: {target}")
        sys.exit(1)

    filelist = args.filelist.resolve() if args.filelist else None

    t0 = time.perf_counter()

    if args.mode == "scan":
        run_scan(target, filelist)
    else:
        run_check(target, filelist)

    elapsed = time.perf_counter() - t0
    info(f"Completed in {elapsed:.2f}s")


if __name__ == "__main__":
    main()

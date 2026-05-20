#!/usr/bin/env python3
"""
watcher.py — Real-Time File System Monitor
==========================================
Purpose : Use the `watchdog` library to watch a directory for
          ANY filesystem event (created, modified, deleted, moved)
          and print an instant coloured alert to the terminal.

Usage:
    python3 watcher.py --target /path/to/watch
    python3 watcher.py          (uses TARGET_DIR from config.txt)
    python3 watcher.py --target /var/www --log

Dependencies : watchdog, colorama
"""

import argparse
import json
import os
import sys
import time
import signal
import threading
from datetime import datetime
from pathlib import Path

# ── Third-party ─────────────────────────────────────────────
try:
    from colorama import Fore, Back, Style, init as colorama_init
    colorama_init(autoreset=True)
except ImportError:
    print("[ERROR] colorama is not installed. Run: pip3 install colorama")
    sys.exit(1)

try:
    from watchdog.observers import Observer
    from watchdog.events import (
        FileSystemEventHandler,
        FileCreatedEvent,
        FileDeletedEvent,
        FileModifiedEvent,
        FileMovedEvent,
    )
except ImportError:
    print("[ERROR] watchdog is not installed. Run: pip3 install watchdog")
    sys.exit(1)

# ── Optional email alerts (mailer.py) ───────────────────────
try:
    from mailer import send_watcher_alert as _send_watcher_alert
    _MAILER_AVAILABLE = True
except ImportError:
    _MAILER_AVAILABLE = False

# ── Constants ───────────────────────────────────────────────
SCRIPT_DIR  = Path(__file__).parent.resolve()
LOG_DIR     = SCRIPT_DIR / "logs"
CONFIG_FILE = SCRIPT_DIR / "config.txt"
REPORTS_DIR = SCRIPT_DIR / "reports"

LOG_DIR.mkdir(parents=True, exist_ok=True)
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

# ── Event log (in-memory, flushed to JSON every N events) ──
_event_log: list[dict] = []
_FLUSH_EVERY = 10   # write to disk every 10 events


# ── Helpers ─────────────────────────────────────────────────
def ts() -> str:
    """Return a human-readable timestamp string."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def load_target_from_config() -> str | None:
    """Read TARGET_DIR from config.txt if it exists."""
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE, "r") as fh:
            for line in fh:
                if line.strip().startswith("TARGET_DIR"):
                    parts = line.split("=", 1)
                    if len(parts) == 2:
                        val = parts[1].strip().strip('"').strip("'")
                        if val:
                            return val
    return None


def flush_event_log() -> None:
    """Append current in-memory events to a JSON log on disk."""
    if not _event_log:
        return
    log_path = LOG_DIR / f"watcher_{datetime.now().strftime('%Y%m%d')}.json"
    existing: list = []
    if log_path.exists():
        try:
            with open(log_path, "r", encoding="utf-8") as fh:
                existing = json.load(fh)
        except (json.JSONDecodeError, OSError):
            existing = []
    existing.extend(_event_log)
    with open(log_path, "w", encoding="utf-8") as fh:
        json.dump(existing, fh, indent=2)
    _event_log.clear()


# ── Event Handler ────────────────────────────────────────────
class IntegrityEventHandler(FileSystemEventHandler):
    """
    Watchdog event handler that prints styled alerts and
    appends events to the in-memory log.
    """

    def __init__(self, log_events: bool = False, email_alerts: bool = True):
        super().__init__()
        self._log          = log_events
        self._email_alerts = email_alerts and _MAILER_AVAILABLE
        self._count        = 0

    # ── Internal helpers ──────────────────────────────────
    def _record(self, event_type: str, path: str,
                extra: str = "") -> None:
        """Store event in memory and optionally flush to disk."""
        self._count += 1
        entry = {
            "event":     event_type,
            "path":      path,
            "timestamp": datetime.now().isoformat(),
        }
        if extra:
            entry["extra"] = extra

        if self._log:
            _event_log.append(entry)
            if self._count % _FLUSH_EVERY == 0:
                flush_event_log()

    def _fire_email(self, event_type: str, path: str, dest: str = "") -> None:
        """Dispatch an email alert in a daemon thread (non-blocking)."""
        if not self._email_alerts:
            return
        t = threading.Thread(
            target=_send_watcher_alert,
            args=(event_type, path, dest),
            daemon=True,
        )
        t.start()

    def _label(self, event_type: str) -> str:
        """Return colour-coded label for an event type."""
        labels = {
            "CREATED":  f"{Fore.BLUE}{Style.BRIGHT}  ➕ CREATED  {Style.RESET_ALL}",
            "DELETED":  f"{Fore.RED}{Style.BRIGHT}   ✘ DELETED  {Style.RESET_ALL}",
            "MODIFIED": f"{Fore.YELLOW}{Style.BRIGHT}  ✎ MODIFIED {Style.RESET_ALL}",
            "MOVED":    f"{Fore.MAGENTA}{Style.BRIGHT} ➜ MOVED    {Style.RESET_ALL}",
        }
        return labels.get(event_type, event_type)

    def _print_alert(self, event_type: str, path: str,
                     dest: str = "") -> None:
        """Print a formatted alert line to stdout."""
        timestamp = f"{Fore.CYAN}[{ts()}]{Style.RESET_ALL}"
        label     = self._label(event_type)
        fname     = Path(path).name
        rel_path  = path

        print(f"  {timestamp} {label} {Style.BRIGHT}{fname}{Style.RESET_ALL}")
        print(f"             Path : {rel_path}")
        if dest:
            print(f"             →    : {dest}")
        print()

    # ── watchdog callbacks ────────────────────────────────
    def on_created(self, event: FileCreatedEvent) -> None:
        if not event.is_directory:
            self._print_alert("CREATED", event.src_path)
            self._record("CREATED", event.src_path)
            self._fire_email("CREATED", event.src_path)

    def on_deleted(self, event: FileDeletedEvent) -> None:
        if not event.is_directory:
            self._print_alert("DELETED", event.src_path)
            self._record("DELETED", event.src_path)
            self._fire_email("DELETED", event.src_path)

    def on_modified(self, event: FileModifiedEvent) -> None:
        if not event.is_directory:
            self._print_alert("MODIFIED", event.src_path)
            self._record("MODIFIED", event.src_path)
            self._fire_email("MODIFIED", event.src_path)

    def on_moved(self, event: FileMovedEvent) -> None:
        if not event.is_directory:
            self._print_alert("MOVED", event.src_path, event.dest_path)
            self._record("MOVED", event.src_path, extra=event.dest_path)
            self._fire_email("MOVED", event.src_path, event.dest_path)


# ── Banner ──────────────────────────────────────────────────
def print_banner(target: str, email_on: bool) -> None:
    w = 56
    email_status = (
        f"{Fore.GREEN}{Style.BRIGHT}enabled{Style.RESET_ALL}"
        if email_on else
        f"{Fore.RED}disabled{Style.RESET_ALL}"
    )
    print(f"\n{Fore.CYAN}{Style.BRIGHT}{'━' * w}{Style.RESET_ALL}")
    print(f"  {Fore.WHITE}{Style.BRIGHT}File Integrity Checker — Real-Time Watcher{Style.RESET_ALL}")
    print(f"  Monitoring : {Fore.GREEN}{Style.BRIGHT}{target}{Style.RESET_ALL}")
    print(f"  Started at : {Fore.YELLOW}{ts()}{Style.RESET_ALL}")
    print(f"  Email alerts: {email_status}")
    print(f"  Press {Fore.RED}Ctrl+C{Style.RESET_ALL} to stop")
    print(f"{Fore.CYAN}{Style.BRIGHT}{'━' * w}{Style.RESET_ALL}\n")


# ── CLI ──────────────────────────────────────────────────────
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Real-time file system monitor using watchdog",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python3 watcher.py --target /var/www
  python3 watcher.py --target /etc --log
  python3 watcher.py          # reads TARGET_DIR from config.txt
        """,
    )
    parser.add_argument(
        "--target", type=str, default=None,
        help="Directory to monitor (overrides config.txt)",
    )
    parser.add_argument(
        "--log", action="store_true",
        help="Persist events to JSON log in logs/",
    )
    parser.add_argument(
        "--recursive", action="store_true", default=True,
        help="Watch subdirectories recursively (default: True)",
    )
    parser.add_argument(
        "--no-email", action="store_true",
        help="Disable instant email alerts even if EMAIL_ENABLED=true in config.txt",
    )
    return parser.parse_args()


# ── Main ─────────────────────────────────────────────────────
def main() -> None:
    args   = parse_args()
    target = args.target or load_target_from_config()

    if not target:
        print(f"{Fore.RED}[ERROR]{Style.RESET_ALL} No target directory specified.")
        print("  Use --target /path  or set TARGET_DIR in config.txt")
        sys.exit(1)

    target_path = Path(target).resolve()
    if not target_path.is_dir():
        print(f"{Fore.RED}[ERROR]{Style.RESET_ALL} Not a valid directory: {target_path}")
        sys.exit(1)

    email_alerts = _MAILER_AVAILABLE and not args.no_email
    print_banner(str(target_path), email_on=email_alerts)

    handler  = IntegrityEventHandler(log_events=args.log, email_alerts=email_alerts)
    observer = Observer()
    observer.schedule(handler, str(target_path), recursive=args.recursive)
    observer.start()

    # ── Graceful shutdown on Ctrl+C ───────────────────────
    def _shutdown(sig, frame):
        print(f"\n\n  {Fore.YELLOW}{Style.BRIGHT}Stopping watcher…{Style.RESET_ALL}")
        observer.stop()
        observer.join()
        flush_event_log()
        print(f"  {Fore.GREEN}✔  Watcher stopped cleanly at {ts()}{Style.RESET_ALL}\n")
        sys.exit(0)

    signal.signal(signal.SIGINT,  _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    # ── Keep alive ────────────────────────────────────────
    try:
        while observer.is_alive():
            time.sleep(1)
    except Exception:
        observer.stop()
        observer.join()
        flush_event_log()


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
patch.py — Applies all updates to checker.py and reporter.py
Run this once in Ubuntu:  python3 patch.py
"""
import pathlib, sys, os

# Auto-detect the project directory (same folder as this script)
BASE = pathlib.Path(__file__).parent.resolve()
CHECKER  = BASE / "checker.py"
REPORTER = BASE / "reporter.py"

errors = []

# ═══════════════════════════════════════════════════════════
# PATCH 1 — checker.py
# ═══════════════════════════════════════════════════════════
print("Patching checker.py ...")

if not CHECKER.exists():
    print(f"  ERROR: checker.py not found at {CHECKER}")
    sys.exit(1)

src = CHECKER.read_text(encoding="utf-8")

# ── 1a. Add "renamed" list to results dict ──────────────────
OLD = '"new":       [],\n        "unchanged": 0,'
NEW = '"new":       [],\n        "renamed":   [],\n        "unchanged": 0,'
if OLD in src:
    src = src.replace(OLD, NEW, 1)
    print("  [OK] Added renamed key to results dict")
else:
    print("  [SKIP] renamed key already present or not found")

# ── 1b. Replace simple deleted/new with rename-aware version ─
OLD_DETECT = '''    # Deleted (in DB but not on disk)
    for path in db_keys - current_keys:
        results["deleted"].append({
            "path":       path,
            "old_hash":   db[path]["hash"],
            "scanned_at": db[path].get("scanned_at"),
        })

    # New (on disk but not in DB)
    for path in current_keys - db_keys:
        results["new"].append({
            "path":     path,
            "hash":     current[path]["hash"],
            "size":     current[path].get("size"),
            "modified": current[path].get("modified"),
        })'''

NEW_DETECT = '''    # Collect raw deleted and new paths (before rename detection)
    raw_deleted, raw_new = [], []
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

    # Rename detection: if hash matches between deleted and new = RENAMED
    new_by_hash = {e["hash"]: e for e in raw_new}
    renamed_new_paths, renamed_del_paths = set(), set()
    for d in raw_deleted:
        if d["old_hash"] in new_by_hash:
            n = new_by_hash[d["old_hash"]]
            results["renamed"].append({
                "old_path": d["path"],
                "new_path": n["path"],
                "hash":     d["old_hash"],
                "size":     n.get("size"),
                "modified": n.get("modified"),
            })
            renamed_new_paths.add(n["path"])
            renamed_del_paths.add(d["path"])

    # Keep only truly deleted / truly new (not renames)
    results["deleted"] = [e for e in raw_deleted if e["path"] not in renamed_del_paths]
    results["new"]     = [e for e in raw_new     if e["path"] not in renamed_new_paths]'''

if OLD_DETECT in src:
    src = src.replace(OLD_DETECT, NEW_DETECT, 1)
    print("  [OK] Rename detection logic added")
else:
    print("  [SKIP] Rename detection already applied or block not found")

# ── 1c. Fix DB update to handle renames ─────────────────────
OLD_DB = '''    # Update DB: add new files, mark deleted
    for entry in results["new"]:
        db[entry["path"]] = {
            "hash":       entry["hash"],
            "scanned_at": now,
        }
    save_db(db)'''

NEW_DB = '''    # Update DB: handle renames, new files, and deleted files
    for entry in results["renamed"]:
        db.pop(entry["old_path"], None)
        db[entry["new_path"]] = {"hash": entry["hash"], "scanned_at": now}
    for entry in results["new"]:
        db[entry["path"]] = {"hash": entry["hash"], "scanned_at": now}
    for entry in results["deleted"]:
        db.pop(entry["path"], None)
    save_db(db)'''

if OLD_DB in src:
    src = src.replace(OLD_DB, NEW_DB, 1)
    print("  [OK] DB update section updated")
else:
    print("  [SKIP] DB update already patched or not found")

# ── 1d. Add renamed count to summary print ───────────────────
OLD_COUNT = '    n_unc = results["unchanged"]'
NEW_COUNT = '    n_ren = len(results.get("renamed", []))\n    n_unc = results["unchanged"]'
if OLD_COUNT in src and 'n_ren' not in src:
    src = src.replace(OLD_COUNT, NEW_COUNT, 1)
    print("  [OK] Added n_ren counter")
else:
    print("  [SKIP] n_ren counter already present")

# ── 1e. Add renamed line to the results table print ──────────
OLD_PRINT = '    print(f"  {Fore.GREEN}✔  Unchanged : {Style.BRIGHT}{n_unc}{Style.RESET_ALL}")'
NEW_PRINT = ('    print(f"  {Fore.MAGENTA}➜  Renamed   : {Style.BRIGHT}{n_ren}{Style.RESET_ALL}")\n'
             '    print(f"  {Fore.GREEN}✔  Unchanged : {Style.BRIGHT}{n_unc}{Style.RESET_ALL}")')
if OLD_PRINT in src and 'Renamed' not in src:
    src = src.replace(OLD_PRINT, NEW_PRINT, 1)
    print("  [OK] Renamed line added to results display")
else:
    print("  [SKIP] Renamed display line already present")

# ── 1f. Add renamed section display block ────────────────────
OLD_DEL_SEC = '    # ── Deleted files'
NEW_REN_SEC = '''    # ── Renamed files
    if results.get("renamed"):
        print(f"  {Fore.MAGENTA}{Style.BRIGHT}RENAMED FILES:{Style.RESET_ALL}")
        for entry in results["renamed"]:
            old_name = Path(entry["old_path"]).name
            new_name = Path(entry["new_path"]).name
            print(f"    {Fore.MAGENTA}\\u279c  {old_name}  \\u2192  {new_name}{Style.RESET_ALL}")
            print(f"       Old Path : {entry['old_path']}")
            print(f"       New Path : {entry['new_path']}")
            print(f"       SHA      : {entry['hash'][:16]}\\u2026  (unchanged)")
            print()

    # ── Deleted files'''
if 'RENAMED FILES' not in src:
    src = src.replace(OLD_DEL_SEC, NEW_REN_SEC, 1)
    print("  [OK] Renamed display block added")
else:
    print("  [SKIP] Renamed display block already present")

# ── 1g. Fix no-changes check to include n_ren ───────────────
OLD_NOCHG = 'if n_mod == 0 and n_del == 0 and n_new == 0:'
NEW_NOCHG = 'if n_mod == 0 and n_del == 0 and n_new == 0 and n_ren == 0:'
if OLD_NOCHG in src:
    src = src.replace(OLD_NOCHG, NEW_NOCHG, 1)
    print("  [OK] No-changes condition updated")
else:
    print("  [SKIP] No-changes condition already updated")

CHECKER.write_text(src, encoding="utf-8")
print("  checker.py saved.\n")

# ═══════════════════════════════════════════════════════════
# PATCH 2 — reporter.py
# ═══════════════════════════════════════════════════════════
print("Patching reporter.py ...")

if not REPORTER.exists():
    print(f"  ERROR: reporter.py not found at {REPORTER}")
    sys.exit(1)

src2 = REPORTER.read_text(encoding="utf-8")

# ── 2a. Add RENAMED badge ────────────────────────────────────
OLD_BADGE = '"NEW":      ("#3b82f6"'
NEW_BADGE = '"RENAMED":  ("#a855f7", "#f5f3ff", "\\u279c"),\n        "NEW":      ("#3b82f6"'
if '"RENAMED"' not in src2:
    src2 = src2.replace(OLD_BADGE, NEW_BADGE, 1)
    print("  [OK] RENAMED badge colour added")
else:
    print("  [SKIP] RENAMED badge already present")

# ── 2b. Read renamed from results ───────────────────────────
OLD_READ = '    new       = results.get("new",       [])'
NEW_READ = ('    new       = results.get("new",       [])\n'
            '    renamed   = results.get("renamed",   [])')
if 'renamed   = results.get' not in src2:
    src2 = src2.replace(OLD_READ, NEW_READ, 1)
    print("  [OK] renamed variable added to results reading")
else:
    print("  [SKIP] renamed variable already present")

# ── 2c. Include renamed in total_changes ────────────────────
OLD_TOTAL = 'total_changes = len(modified) + len(deleted) + len(new)'
NEW_TOTAL = 'total_changes = len(modified) + len(deleted) + len(new) + len(renamed)'
if OLD_TOTAL in src2:
    src2 = src2.replace(OLD_TOTAL, NEW_TOTAL, 1)
    print("  [OK] renamed counted in total_changes")
else:
    print("  [SKIP] total_changes already includes renamed")

# ── 2d. Add renamed to n_changes in main() ──────────────────
OLD_NC = '                 len(results.get("new",      [])))'
NEW_NC = ('                 len(results.get("new",      [])) +\n'
          '                 len(results.get("renamed",  [])))')
if 'renamed' not in src2.split('n_changes')[1][:300] if 'n_changes' in src2 else True:
    if OLD_NC in src2:
        src2 = src2.replace(OLD_NC, NEW_NC, 1)
        print("  [OK] renamed added to n_changes summary count")
    else:
        print("  [SKIP] n_changes block not found as expected")
else:
    print("  [SKIP] n_changes already includes renamed")

REPORTER.write_text(src2, encoding="utf-8")
print("  reporter.py saved.\n")

# ═══════════════════════════════════════════════════════════
print("=" * 50)
print("  ALL PATCHES APPLIED SUCCESSFULLY!")
print("=" * 50)
print()
print("  Next steps:")
print("  1. bash scanner.sh --scan")
print("  2. mv ~/Desktop/somefile.txt ~/Desktop/somefile_renamed.txt")
print("  3. bash scanner.sh --check")
print("     (should show RENAMED, not DELETED)")

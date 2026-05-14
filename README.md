# 🔒 File Integrity Checker

A production-ready **File Integrity Monitoring (FIM)** system built with
**Python 3** and **Bash**, designed for **Ubuntu 22.04+**.

It detects **modified**, **deleted**, and **new** files by comparing
SHA-256 cryptographic hashes against a stored baseline.

---

## 📁 Project Structure

```
integrity-checker/
├── setup.sh              # Installs all dependencies (apt + pip)
├── scanner.sh            # Linux find-based file scanner → calls checker.py
├── checker.py            # SHA-256 hashing engine (scan / check modes)
├── watcher.py            # Real-time watchdog file monitor
├── reporter.py           # Generates clean HTML integrity report
├── cron.sh               # Installs nightly cron job
├── config.txt            # User-editable configuration
├── database/
│   ├── fingerprints.json # Stored SHA-256 baselines
│   └── last_check.json   # Most recent check results (reporter input)
├── reports/
│   └── report.html       # Latest generated HTML report
└── logs/                 # Auto-created: scanner, watcher, cron logs
```

---

## ⚙️ Requirements

| Requirement | Version |
|-------------|---------|
| OS          | Ubuntu 22.04+ |
| Python      | 3.10+  |
| pip         | latest  |
| Shell       | Bash    |

---

## 🚀 Quick Start

### 1. Clone / copy the project

```bash
git clone https://github.com/yourname/file-integrity-checker.git
cd integrity-checker
```

### 2. Install dependencies

```bash
sudo bash setup.sh
```

This installs:
- `python3`, `python3-pip`, `python3-venv`
- `cron`, `curl`, `jq`
- Python libraries: `colorama`, `watchdog`

### 3. Configure target directory

Edit `config.txt`:

```ini
TARGET_DIR = /var/www/html   # ← change to your directory
```

---

## 🛠️ Usage

### Build Baseline Snapshot

```bash
bash scanner.sh --scan
# or with explicit directory:
bash scanner.sh /var/www/html --scan
```

This hashes every file and saves to `database/fingerprints.json`.

---

### Check for Changes

```bash
bash scanner.sh --check
```

Compares current file hashes to the stored baseline.
Outputs **coloured** results:

| Colour | Meaning |
|--------|---------|
| 🟡 Yellow | Modified file |
| 🔴 Red    | Deleted file  |
| 🔵 Blue   | New file      |
| 🟢 Green  | Unchanged     |

---

### Check + Generate HTML Report

```bash
bash scanner.sh --check --report
# Report saved to: reports/report.html
```

Or generate the report independently:

```bash
python3 reporter.py
python3 reporter.py --open   # opens in browser
```

---

### Real-Time Monitoring (Watchdog)

```bash
python3 watcher.py --target /var/www/html
# Press Ctrl+C to stop
```

With event logging:

```bash
python3 watcher.py --target /var/www/html --log
# Events saved to: logs/watcher_YYYYMMDD.json
```

---

### Schedule Nightly Checks (Cron)

```bash
bash cron.sh --install   # adds cron job at midnight
bash cron.sh --status    # view current cron jobs
bash cron.sh --remove    # remove the cron job
bash cron.sh --test      # run check right now (dry run)
```

The cron job:
- Runs `checker.py --mode check` every night at **00:00**
- Generates an HTML report automatically
- Logs all output to `logs/cron_YYYYMMDD.log`

---

## 🔧 Direct Python Usage

```bash
# Scan (build baseline)
python3 checker.py --mode scan --target /var/www/html

# Check (compare)
python3 checker.py --mode check --target /var/www/html

# With file list from scanner.sh
python3 checker.py --mode scan --target /etc --filelist /tmp/files.txt
```

---

## 📊 Sample Terminal Output

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  MODE: CHECK — Comparing Against Baseline
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  ── Check Results ─────────────────────────────────────
  ⚠  Modified  : 2
  ✘  Deleted   : 1
  ➕ New       : 3
  ✔  Unchanged : 147

  MODIFIED FILES:
    ~ index.php
       Path    : /var/www/html/index.php
       Old SHA : a1b2c3d4e5f6…
       New SHA : f9e8d7c6b5a4…
       Changed : 2026-05-09T00:05:12
```

---

## 📋 File Descriptions

| File | Language | Description |
|------|----------|-------------|
| `setup.sh` | Bash | One-shot dependency installer |
| `scanner.sh` | Bash | `find`-based scanner, dispatches to Python |
| `checker.py` | Python | SHA-256 engine: scan & check modes |
| `watcher.py` | Python | Real-time `watchdog` monitor |
| `reporter.py` | Python | HTML report generator |
| `cron.sh` | Bash | Cron job lifecycle manager |
| `config.txt` | Text | User configuration |

---

## 🗃️ Database Schema

`database/fingerprints.json`:

```json
{
  "/var/www/html/index.php": {
    "hash": "sha256hexdigest...",
    "scanned_at": "2026-05-09T00:00:01.123456",
    "size": 4096,
    "modified": "2026-05-08T23:59:00",
    "mode": "0o100644"
  }
}
```

---

## 🔐 Security Notes

- Only **SHA-256** is used (cryptographically secure).
- The fingerprint DB should be stored on **read-only media** or a
  **remote trusted location** in production.
- Run `setup.sh` and `cron.sh` as the **same user** who owns the monitored files.
- Consider protecting `database/fingerprints.json` with `chmod 600`.

---

## 📝 License

MIT — free to use, modify, and distribute.


successfully cloned in linux.
# 🔒 File Integrity Checker

A production-ready **File Integrity Monitoring (FIM)** system built with
**Python 3** and **Bash**, designed for **Ubuntu 22.04+**.

Detects **modified**, **deleted**, **new**, and **renamed** files by comparing
SHA-256 cryptographic hashes against a stored baseline — with **Gmail email alerts**
and an **auto-start background service**.

---

## 📁 Project Structure

```
integrity-checker/
├── setup.sh              # Installs all dependencies (apt + pip)
├── scanner.sh            # Main entry point: scan / check / report / watch
├── checker.py            # SHA-256 hashing engine (scan / check / rename detection)
├── watcher.py            # Real-time watchdog file monitor
├── reporter.py           # Generates dark-themed HTML integrity report
├── mailer.py             # Gmail HTML email alert system
├── cron.sh               # Installs/manages nightly cron job
├── install_service.sh    # Installs watcher as a systemd auto-start service
├── config.txt            # User-editable configuration
├── database/
│   ├── fingerprints.json # Stored SHA-256 baselines
│   └── last_check.json   # Most recent check results
├── reports/
│   └── report.html       # Latest generated HTML report
└── logs/                 # Auto-created: scanner, watcher, cron logs
```

---

## ⚙️ Requirements

| Requirement | Version |
|-------------|---------|
| OS          | Ubuntu 22.04 / 24.04 / 26.04 |
| Python      | 3.10+  |
| Shell       | Bash    |

---

## 🚀 Quick Start

### 1. Clone the project

```bash
git clone https://github.com/hamzamanzoor0055/File-Integrity-Checker.git
cd integrity-checker
```

### 2. Install all dependencies

```bash
sudo bash setup.sh
```

Installs: `python3`, `python3-pip`, `python3-venv`, `cron`, `curl`, `jq`, `colorama`, `watchdog`

### 3. Configure target directory

```bash
bash scanner.sh --config     # interactive wizard (recommended)
# OR edit manually:
nano config.txt              # set TARGET_DIR = /your/folder
```

### 4. Take the first baseline snapshot

```bash
bash scanner.sh --scan
```

---

## 🛠️ All Commands

### Scan — Build Baseline

```bash
bash scanner.sh --scan                    # scan folder from config.txt
bash scanner.sh /home/hamza/Desktop --scan  # one-time folder override
```

### Check — Detect Changes

```bash
bash scanner.sh --check                   # detect all changes
bash scanner.sh --check --report          # detect changes + HTML report
bash scanner.sh /etc --check              # one-time folder override
```

**Detects:**

| Colour | Symbol | Meaning |
|--------|--------|---------|
| 🟡 Yellow | `~` | File **modified** |
| 🔴 Red    | `✘` | File **deleted**  |
| 🔵 Blue   | `➕` | **New** file      |
| 🟣 Purple | `➜` | File **renamed**  |
| 🟢 Green  | `✔` | **Unchanged**     |

### HTML Report

```bash
bash scanner.sh --check --report     # check + generate report
python3 reporter.py                  # generate from last check
python3 reporter.py --open           # generate + open in browser
python3 reporter.py --output my.html # custom filename
xdg-open reports/report.html        # open latest report
```

### Real-Time Watcher

```bash
python3 watcher.py                         # watch folder from config.txt
python3 watcher.py --target /path/to/dir   # watch specific folder
python3 watcher.py --log                   # watch + save events to logs/
bash scanner.sh --watch                    # same via scanner.sh
# Press Ctrl+C to stop
```

### Nightly Cron Job

```bash
bash cron.sh --install    # schedule midnight check
bash cron.sh --status     # check if active
bash cron.sh --remove     # remove the schedule
bash cron.sh --test       # run check right now
```

---

## 🔔 Gmail Email Alerts

After every `--check`, `mailer.py` is called automatically.
If changes are detected it sends a dark-themed HTML email with a full summary.

### Setup

Edit `config.txt`:

```ini
EMAIL_ENABLED   = true
EMAIL_FROM      = you@gmail.com
EMAIL_TO        = you@gmail.com
EMAIL_SMTP_HOST = smtp.gmail.com
EMAIL_SMTP_PORT = 587
EMAIL_SMTP_USER = you@gmail.com
EMAIL_SMTP_PASS = xxxx xxxx xxxx xxxx    # Gmail App Password (NOT regular password)
```

> ⚠️ Get a Gmail App Password at: https://myaccount.google.com/apppasswords
> (Requires 2-Step Verification to be enabled)

### Test manually

```bash
bash scanner.sh --check        # runs check + sends email automatically
# OR trigger mailer directly:
python3 mailer.py
```

**Severity levels in the email:**
- 🟢 **CLEAN** — no changes
- 🟡 **MEDIUM** — 1–5 changes
- 🔴 **HIGH** — 6+ changes

---

## 🖥️ Auto-Start Background Service (Systemd)

Installs `watcher.py` as a Linux systemd service that **starts automatically on every boot**.

### Install (one-time)

```bash
sudo bash install_service.sh install
```

### All service commands

```bash
sudo bash install_service.sh install   # install + enable on boot + start now
sudo bash install_service.sh status    # check if running
sudo bash install_service.sh logs      # stream live events (Ctrl+C to stop)
sudo bash install_service.sh remove    # uninstall completely
```

Or via systemctl directly:

```bash
sudo systemctl status integrity-watcher
sudo systemctl stop integrity-watcher
sudo systemctl restart integrity-watcher
sudo journalctl -fu integrity-watcher    # live log stream
```

---

## 🔧 Direct Python Usage

```bash
# Build baseline
python3 checker.py --mode scan  --target /home/hamza/Desktop

# Check for changes
python3 checker.py --mode check --target /home/hamza/Desktop

# With file list from scanner.sh
python3 checker.py --mode scan --target /etc --filelist /tmp/files.txt
```

---

## 📊 Sample Terminal Output

```
── Check Results ──────────────────────────────────
  ⚠  Modified  : 1
  ✘  Deleted   : 0
  ➕ New       : 2
  ➜  Renamed   : 1
  ✔  Unchanged : 20

MODIFIED FILES:
  ~ notes.txt
     Path    : /home/hamza/Desktop/notes.txt
     Old SHA : a1b2c3d4e5f6…
     New SHA : f9e8d7c6b5a4…

RENAMED FILES:
  ➜  oldname.txt  →  newname.txt
     Old Path : /home/hamza/Desktop/oldname.txt
     New Path : /home/hamza/Desktop/newname.txt
     SHA      : abc123…  (unchanged)

NEW FILES DETECTED:
  ➕ report.pdf
     Path : /home/hamza/Desktop/report.pdf
```

---

## 📋 File Reference

| File | Language | Description |
|------|----------|-------------|
| `setup.sh` | Bash | One-shot dependency installer |
| `scanner.sh` | Bash | Main entry: scan / check / report / watch |
| `checker.py` | Python | SHA-256 engine with rename detection |
| `watcher.py` | Python | Real-time `watchdog` monitor |
| `reporter.py` | Python | Dark-themed HTML report generator |
| `mailer.py` | Python | Gmail HTML email alert sender |
| `cron.sh` | Bash | Nightly cron job manager |
| `install_service.sh` | Bash | Systemd auto-start service manager |
| `config.txt` | Text | All user settings |

---

## 🗃️ Database Schema

`database/fingerprints.json`:

```json
{
  "/home/hamza/Desktop/notes.txt": {
    "hash": "sha256hexdigest...",
    "scanned_at": "2026-05-19T01:00:00.000000",
    "size": 4096,
    "modified": "2026-05-18T23:59:00",
    "mode": "0o100644"
  }
}
```

---

## 🔐 Security Notes

- Only **SHA-256** is used (cryptographically secure).
- The fingerprint DB should be stored on **read-only media** or a
  **remote trusted location** in production.
- Protect `database/fingerprints.json` with `chmod 600` in sensitive environments.
- Gmail credentials in `config.txt` — use `chmod 600 config.txt` to restrict access.

---

## 📝 License

MIT — free to use, modify, and distribute.
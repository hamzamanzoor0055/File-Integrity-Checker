#!/usr/bin/env python3
"""
mailer.py — Email Alert System for File Integrity Checker
==========================================================
Purpose : Read last_check.json and send an HTML email alert
          whenever file changes are detected.

Config keys in config.txt:
    EMAIL_ENABLED   = true
    EMAIL_FROM      = you@gmail.com
    EMAIL_TO        = recipient@example.com
    EMAIL_SMTP_HOST = smtp.gmail.com
    EMAIL_SMTP_PORT = 587
    EMAIL_SMTP_USER = you@gmail.com
    EMAIL_SMTP_PASS = your_app_password_here

Usage:
    python3 mailer.py              ← called automatically by scanner.sh
"""

import json
import smtplib
import sys
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

# ── Paths ────────────────────────────────────────────────────
SCRIPT_DIR  = Path(__file__).parent.resolve()
CONFIG_FILE = SCRIPT_DIR / "config.txt"
LAST_CHECK  = SCRIPT_DIR / "database" / "last_check.json"


# ── Config loader ────────────────────────────────────────────
def load_config() -> dict:
    cfg = {}
    if not CONFIG_FILE.exists():
        return cfg
    with open(CONFIG_FILE, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            cfg[key.strip()] = val.strip()
    return cfg


# ── HTML email builder ───────────────────────────────────────
def build_html(results: dict) -> str:
    modified  = results.get("modified",  [])
    deleted   = results.get("deleted",   [])
    new       = results.get("new",       [])
    renamed   = results.get("renamed",   [])
    unchanged = results.get("unchanged", 0)
    target    = results.get("target",    "Unknown")
    checked_at = results.get("checked_at", datetime.now().isoformat())[:19].replace("T", " ")

    n_mod = len(modified)
    n_del = len(deleted)
    n_new = len(new)
    n_ren = len(renamed)
    total = n_mod + n_del + n_new + n_ren

    severity_color = "#ef4444" if total > 5 else "#f59e0b" if total > 0 else "#22c55e"
    severity_label = "HIGH"    if total > 5 else "MEDIUM"  if total > 0 else "CLEAN"

    def stat_card(label, count, color):
        return (
            f'<div style="background:{color}22;border:1px solid {color};border-radius:8px;'
            f'padding:14px 20px;text-align:center;min-width:90px;">'
            f'<div style="font-size:26px;font-weight:700;color:{color};">{count}</div>'
            f'<div style="font-size:11px;color:#94a3b8;margin-top:4px;">{label}</div></div>'
        )

    stats_html = (
        stat_card("MODIFIED",  n_mod,     "#f59e0b") +
        stat_card("DELETED",   n_del,     "#ef4444") +
        stat_card("NEW",       n_new,     "#3b82f6") +
        stat_card("RENAMED",   n_ren,     "#a855f7") +
        stat_card("UNCHANGED", unchanged, "#22c55e")
    )

    def badge(text, color):
        return (
            f'<span style="background:{color};color:#fff;padding:2px 8px;'
            f'border-radius:4px;font-size:11px;font-weight:600;">{text}</span>'
        )

    rows = ""
    for e in modified:
        rows += (
            f'<tr><td style="padding:10px 12px;">{badge("MODIFIED","#f59e0b")}</td>'
            f'<td style="padding:10px 12px;font-family:monospace;font-size:12px;color:#e2e8f0;">'
            f'{Path(e["path"]).name}</td>'
            f'<td style="padding:10px 12px;font-family:monospace;font-size:11px;color:#94a3b8;">'
            f'{e["path"]}</td></tr>'
        )
    for e in deleted:
        rows += (
            f'<tr><td style="padding:10px 12px;">{badge("DELETED","#ef4444")}</td>'
            f'<td style="padding:10px 12px;font-family:monospace;font-size:12px;color:#e2e8f0;">'
            f'{Path(e["path"]).name}</td>'
            f'<td style="padding:10px 12px;font-family:monospace;font-size:11px;color:#94a3b8;">'
            f'{e["path"]}</td></tr>'
        )
    for e in new:
        rows += (
            f'<tr><td style="padding:10px 12px;">{badge("NEW","#3b82f6")}</td>'
            f'<td style="padding:10px 12px;font-family:monospace;font-size:12px;color:#e2e8f0;">'
            f'{Path(e["path"]).name}</td>'
            f'<td style="padding:10px 12px;font-family:monospace;font-size:11px;color:#94a3b8;">'
            f'{e["path"]}</td></tr>'
        )
    for e in renamed:
        rows += (
            f'<tr><td style="padding:10px 12px;">{badge("RENAMED","#a855f7")}</td>'
            f'<td style="padding:10px 12px;font-family:monospace;font-size:12px;color:#e2e8f0;">'
            f'{Path(e["old_path"]).name} → {Path(e["new_path"]).name}</td>'
            f'<td style="padding:10px 12px;font-family:monospace;font-size:11px;color:#94a3b8;">'
            f'{e["old_path"]}</td></tr>'
        )

    if not rows:
        rows = '<tr><td colspan="3" style="padding:16px;text-align:center;color:#22c55e;">✔ All files are intact.</td></tr>'

    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"></head>
<body style="margin:0;padding:0;background:#0a0f1e;font-family:'Segoe UI',Arial,sans-serif;color:#e2e8f0;">
<div style="max-width:700px;margin:32px auto;background:#0f172a;border-radius:12px;
            border:1px solid #1e293b;box-shadow:0 8px 32px rgba(0,0,0,0.5);overflow:hidden;">

  <!-- Header -->
  <div style="background:linear-gradient(135deg,#1e1b4b,#0f172a);padding:32px;
              border-bottom:1px solid #1e293b;text-align:center;">
    <div style="font-size:36px;margin-bottom:8px;">🔒</div>
    <h1 style="margin:0;font-size:22px;color:#e2e8f0;font-weight:700;">File Integrity Alert</h1>
    <p style="margin:8px 0 0;color:#64748b;font-size:13px;">
      {total} change(s) detected in your monitored directory
    </p>
  </div>

  <!-- Meta -->
  <div style="padding:20px 32px;background:#131929;border-bottom:1px solid #1e293b;">
    <table style="width:100%;border-collapse:collapse;">
      <tr>
        <td style="padding:4px 16px 4px 0;">
          <div style="color:#64748b;font-size:11px;">MONITORED PATH</div>
          <div style="color:#60a5fa;font-family:monospace;font-size:13px;">{target}</div>
        </td>
        <td style="padding:4px 16px;">
          <div style="color:#64748b;font-size:11px;">DETECTED AT</div>
          <div style="color:#e2e8f0;font-size:13px;">{checked_at}</div>
        </td>
        <td style="padding:4px 0 4px 16px;">
          <div style="color:#64748b;font-size:11px;">SEVERITY</div>
          <div style="color:{severity_color};font-weight:700;font-size:13px;">{severity_label}</div>
        </td>
      </tr>
    </table>
  </div>

  <!-- Stats -->
  <div style="padding:24px 32px;border-bottom:1px solid #1e293b;">
    <p style="margin:0 0 14px;color:#64748b;font-size:11px;text-transform:uppercase;letter-spacing:1px;">Summary</p>
    <div style="display:flex;gap:12px;flex-wrap:wrap;">{stats_html}</div>
  </div>

  <!-- Table -->
  <div style="padding:24px 32px;border-bottom:1px solid #1e293b;">
    <p style="margin:0 0 10px;color:#64748b;font-size:11px;text-transform:uppercase;letter-spacing:1px;">Changed Files</p>
    <table style="width:100%;border-collapse:collapse;">
      <thead>
        <tr style="background:#1e293b;">
          <th style="padding:10px 12px;text-align:left;color:#94a3b8;font-size:11px;width:100px;">STATUS</th>
          <th style="padding:10px 12px;text-align:left;color:#94a3b8;font-size:11px;">FILE</th>
          <th style="padding:10px 12px;text-align:left;color:#94a3b8;font-size:11px;">FULL PATH</th>
        </tr>
      </thead>
      <tbody>{rows}</tbody>
    </table>
  </div>

  <!-- Footer -->
  <div style="padding:20px 32px;text-align:center;">
    <p style="margin:0;color:#334155;font-size:11px;">
      File Integrity Checker • Automated Security Alert<br>
      Run <code style="color:#60a5fa;">bash scanner.sh --check --report</code> to view the full HTML report.
    </p>
  </div>

</div>
</body>
</html>"""


# ── Email sender ─────────────────────────────────────────────
def send_email(cfg: dict, subject: str, html_body: str) -> None:
    host      = cfg.get("EMAIL_SMTP_HOST", "smtp.gmail.com")
    port      = int(cfg.get("EMAIL_SMTP_PORT", "587"))
    smtp_user = cfg.get("EMAIL_SMTP_USER", "")
    smtp_pass = cfg.get("EMAIL_SMTP_PASS", "")
    from_addr = cfg.get("EMAIL_FROM", smtp_user)
    to_addr   = cfg.get("EMAIL_TO",   "")

    if not to_addr:
        print("  [mailer] ✘  EMAIL_TO is not set in config.txt", file=sys.stderr)
        sys.exit(1)
    if not smtp_user or not smtp_pass:
        print("  [mailer] ✘  EMAIL_SMTP_USER / EMAIL_SMTP_PASS not set in config.txt", file=sys.stderr)
        sys.exit(1)

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"]    = f"File Integrity Checker <{from_addr}>"
    msg["To"]      = to_addr
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    print(f"  [mailer] Connecting to {host}:{port}...")
    with smtplib.SMTP(host, port, timeout=15) as server:
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(smtp_user, smtp_pass)
        server.sendmail(from_addr, [to_addr], msg.as_string())

    print(f"  [mailer] ✔  Alert email sent → {to_addr}")


# ── Real-time watcher alert (called directly by watcher.py) ──
def send_watcher_alert(event_type: str, path: str, dest: str = "") -> None:
    """
    Send an instant email alert for a single filesystem event detected
    by watcher.py.  Errors are printed to stderr but never raised —
    this function is designed to run safely inside a daemon thread.
    """
    cfg = load_config()
    if cfg.get("EMAIL_ENABLED", "false").lower() != "true":
        return

    now    = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    fname  = Path(path).name

    color_map = {
        "CREATED":  "#3b82f6",
        "DELETED":  "#ef4444",
        "MODIFIED": "#f59e0b",
        "MOVED":    "#a855f7",
    }
    badge_color = color_map.get(event_type, "#64748b")

    dest_row = ""
    if dest:
        dest_row = (
            f'<tr><td style="padding:6px 16px 6px 0;color:#64748b;font-size:11px;">'
            f'MOVED TO</td>'
            f'<td style="color:#e2e8f0;font-family:monospace;font-size:12px;">'
            f'{dest}</td></tr>'
        )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"></head>
<body style="margin:0;padding:0;background:#0a0f1e;font-family:'Segoe UI',Arial,sans-serif;color:#e2e8f0;">
<div style="max-width:600px;margin:32px auto;background:#0f172a;border-radius:12px;
            border:1px solid #1e293b;box-shadow:0 8px 32px rgba(0,0,0,0.5);overflow:hidden;">

  <!-- Header -->
  <div style="background:linear-gradient(135deg,#1e1b4b,#0f172a);padding:28px 32px;
              border-bottom:1px solid #1e293b;text-align:center;">
    <div style="font-size:34px;margin-bottom:8px;">🔒</div>
    <h1 style="margin:0;font-size:20px;color:#e2e8f0;font-weight:700;">
      Real-Time File Change Detected</h1>
    <p style="margin:8px 0 0;color:#64748b;font-size:13px;">
      Watcher triggered at {now}</p>
  </div>

  <!-- Event detail -->
  <div style="padding:24px 32px;border-bottom:1px solid #1e293b;">
    <table style="width:100%;border-collapse:collapse;">
      <tr>
        <td style="padding:6px 16px 6px 0;color:#64748b;font-size:11px;">EVENT</td>
        <td><span style="background:{badge_color};color:#fff;padding:3px 10px;
                  border-radius:4px;font-size:12px;font-weight:600;">{event_type}</span></td>
      </tr>
      <tr>
        <td style="padding:6px 16px 6px 0;color:#64748b;font-size:11px;">FILE</td>
        <td style="color:#e2e8f0;font-weight:600;font-size:14px;">{fname}</td>
      </tr>
      <tr>
        <td style="padding:6px 16px 6px 0;color:#64748b;font-size:11px;">FULL PATH</td>
        <td style="color:#60a5fa;font-family:monospace;font-size:12px;">{path}</td>
      </tr>
      {dest_row}
    </table>
  </div>

  <!-- Footer -->
  <div style="padding:18px 32px;text-align:center;">
    <p style="margin:0;color:#334155;font-size:11px;">
      File Integrity Checker • Real-Time Watcher Alert
    </p>
  </div>

</div>
</body>
</html>"""

    subject = f"🔒 [{event_type}] {fname} — File Integrity Watcher"
    try:
        send_email(cfg, subject, html)
    except Exception as exc:
        print(f"  [mailer] ✘  Watcher email failed: {exc}", file=sys.stderr)


# ── Entry point ──────────────────────────────────────────────
def main() -> None:
    cfg = load_config()

    if cfg.get("EMAIL_ENABLED", "false").lower() != "true":
        print("  [mailer] Email alerts disabled. Set EMAIL_ENABLED = true in config.txt to enable.")
        sys.exit(0)

    if not LAST_CHECK.exists():
        print("  [mailer] ✘  No last_check.json found — run: bash scanner.sh --check", file=sys.stderr)
        sys.exit(1)

    with open(LAST_CHECK, "r", encoding="utf-8") as fh:
        results = json.load(fh)

    n_changes = (
        len(results.get("modified", [])) +
        len(results.get("deleted",  [])) +
        len(results.get("new",      [])) +
        len(results.get("renamed",  []))
    )

    if n_changes == 0:
        print("  [mailer] No changes detected — no email sent.")
        sys.exit(0)

    subject = (
        f"🔒 File Integrity Alert — {n_changes} change(s) detected "
        f"in {results.get('target', 'monitored directory')}"
    )

    try:
        send_email(cfg, subject, build_html(results))
    except smtplib.SMTPAuthenticationError:
        print("  [mailer] ✘  SMTP authentication failed.", file=sys.stderr)
        print("  [mailer]    For Gmail: use an App Password, NOT your regular password.", file=sys.stderr)
        print("  [mailer]    Create one at: https://myaccount.google.com/apppasswords", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print(f"  [mailer] ✘  Failed to send email: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

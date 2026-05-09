#!/usr/bin/env python3
"""
reporter.py — HTML Report Generator
=====================================
Purpose : Read the last check results from database/last_check.json
          and produce a clean, styled HTML report saved to reports/.

Usage:
    python3 reporter.py                     # uses last_check.json
    python3 reporter.py --output my.html    # custom output file name
    python3 reporter.py --open              # open report in browser after
"""

import argparse
import json
import os
import subprocess
import sys
import webbrowser
from datetime import datetime
from pathlib import Path

# ── Third-party ─────────────────────────────────────────────
try:
    from colorama import Fore, Style, init as colorama_init
    colorama_init(autoreset=True)
except ImportError:
    class _Stub:
        def __getattr__(self, _): return ""
    Fore = Style = _Stub()

# ── Constants ───────────────────────────────────────────────
SCRIPT_DIR    = Path(__file__).parent.resolve()
DB_DIR        = SCRIPT_DIR / "database"
REPORTS_DIR   = SCRIPT_DIR / "reports"
LAST_CHECK    = DB_DIR / "last_check.json"

REPORTS_DIR.mkdir(parents=True, exist_ok=True)

# ── Helpers ─────────────────────────────────────────────────
def load_results(path: Path) -> dict:
    """Load the last check JSON produced by checker.py."""
    if not path.exists():
        print(f"{Fore.RED}[ERROR]{Style.RESET_ALL} No check results found at {path}")
        print("  Run: bash scanner.sh --check  first.")
        sys.exit(1)
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def severity_badge(change_type: str) -> str:
    """Return a coloured HTML badge for a change type."""
    colours = {
        "MODIFIED": ("#f59e0b", "✎"),
        "DELETED":  ("#ef4444", "✘"),
        "NEW":      ("#3b82f6", "➕"),
        "RENAMED":  ("#a855f7", "➜"),
    }
    bg, icon = colours.get(change_type, ("#6b7280", "?"))
    return (
        f'<span class="badge" '
        f'style="background:{bg};color:#fff;">'
        f'{icon} {change_type}</span>'
    )


def format_bytes(size: int | None) -> str:
    if size is None:
        return "—"
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


# ── HTML builder ─────────────────────────────────────────────
def build_html(results: dict) -> str:
    """Generate the full HTML report as a string."""

    modified  = results.get("modified",  [])
    deleted   = results.get("deleted",   [])
    new       = results.get("new",       [])
    renamed   = results.get("renamed",   [])   # NEW: rename-aware
    unchanged = results.get("unchanged", 0)
    checked   = results.get("checked_at", "unknown")
    target    = results.get("target",    "—")

    total_changes = len(modified) + len(deleted) + len(new) + len(renamed)
    generated_at  = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # Determine overall status
    if total_changes == 0:
        status_text  = "✔ No Changes Detected"
        status_class = "status-clean"
    else:
        status_text  = f"⚠ {total_changes} Change(s) Found"
        status_class = "status-alert"

    # ── Build change rows ─────────────────────────────────
    rows = ""

    for entry in modified:
        fname = Path(entry["path"]).name
        rows += f"""
        <tr>
          <td class="path-cell">
            <div class="fname">{fname}</div>
            <div class="fpath">{entry['path']}</div>
          </td>
          <td>{severity_badge("MODIFIED")}</td>
          <td class="mono">{entry.get('old_hash','—')[:24]}…</td>
          <td class="mono">{entry.get('new_hash','—')[:24]}…</td>
          <td>{entry.get('modified','—')}</td>
          <td>{format_bytes(entry.get('size'))}</td>
        </tr>"""

    for entry in deleted:
        fname = Path(entry["path"]).name
        rows += f"""
        <tr>
          <td class="path-cell">
            <div class="fname">{fname}</div>
            <div class="fpath">{entry['path']}</div>
          </td>
          <td>{severity_badge("DELETED")}</td>
          <td class="mono">{entry.get('old_hash','—')[:24]}…</td>
          <td class="mono">—</td>
          <td>{entry.get('scanned_at','—')}</td>
          <td>—</td>
        </tr>"""

    for entry in new:
        fname = Path(entry["path"]).name
        rows += f"""
        <tr>
          <td class="path-cell">
            <div class="fname">{fname}</div>
            <div class="fpath">{entry['path']}</div>
          </td>
          <td>{severity_badge("NEW")}</td>
          <td class="mono">—</td>
          <td class="mono">{entry.get('hash','—')[:24]}…</td>
          <td>{entry.get('modified','—')}</td>
          <td>{format_bytes(entry.get('size'))}</td>
        </tr>"""

    # ── Renamed rows ──────────────────────────────────────
    for entry in renamed:
        old_name = Path(entry["old_path"]).name
        new_name = Path(entry["new_path"]).name
        rows += f"""
        <tr>
          <td class="path-cell">
            <div class="fname">{old_name} &nbsp;➜&nbsp; {new_name}</div>
            <div class="fpath">{entry['old_path']}<br/>
              <span style="color:#a855f7;">➜ {entry['new_path']}</span>
            </div>
          </td>
          <td>{severity_badge("RENAMED")}</td>
          <td class="mono">{entry.get('hash','—')[:24]}… <span style="color:#22c55e;font-size:.65rem;">(same)</span></td>
          <td class="mono">{entry.get('hash','—')[:24]}… <span style="color:#22c55e;font-size:.65rem;">(same)</span></td>
          <td>{entry.get('modified','—')}</td>
          <td>{format_bytes(entry.get('size'))}</td>
        </tr>"""

    if not rows:
        rows = """
        <tr>
          <td colspan="6" class="no-changes">
            ✔ &nbsp; All files are intact — no changes detected.
          </td>
        </tr>"""

    # ── Full HTML ─────────────────────────────────────────
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>File Integrity Report — {generated_at}</title>
  <meta name="description"
        content="File integrity check report generated by integrity-checker" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="stylesheet"
        href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap" />
  <style>
    /* ── Reset & base ─────────────────────────────────── */
    *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}

    :root {{
      --bg:        #0f1117;
      --surface:   #1a1d27;
      --surface2:  #22263a;
      --border:    #2e3251;
      --text:      #e2e8f0;
      --muted:     #94a3b8;
      --accent:    #6366f1;
      --accent-lt: #818cf8;
      --green:     #22c55e;
      --yellow:    #f59e0b;
      --red:       #ef4444;
      --blue:      #3b82f6;
      --purple:    #a855f7;
    }}

    body {{
      background: var(--bg);
      color: var(--text);
      font-family: 'Inter', sans-serif;
      font-size: 14px;
      line-height: 1.6;
      min-height: 100vh;
    }}

    /* ── Header ──────────────────────────────────────── */
    .header {{
      background: linear-gradient(135deg, #1e1b4b 0%, #0f172a 60%, #1a1d27 100%);
      border-bottom: 1px solid var(--border);
      padding: 2.5rem 3rem;
      position: relative;
      overflow: hidden;
    }}
    .header::before {{
      content: "";
      position: absolute; inset: 0;
      background: radial-gradient(ellipse at 70% 50%,
                  rgba(99,102,241,0.15) 0%, transparent 70%);
      pointer-events: none;
    }}
    .header-inner {{ position: relative; max-width: 1200px; margin: 0 auto; }}
    .logo {{ font-size: 1.8rem; font-weight: 700; letter-spacing: -0.5px; }}
    .logo span {{ color: var(--accent-lt); }}
    .subtitle {{ color: var(--muted); margin-top: .25rem; font-size: .875rem; }}

    /* ── Status badge ────────────────────────────────── */
    .status-banner {{
      display: inline-flex; align-items: center; gap: .6rem;
      margin-top: 1.25rem; padding: .5rem 1.2rem;
      border-radius: 2rem; font-weight: 600; font-size: .9rem;
    }}
    .status-clean {{
      background: rgba(34,197,94,.15);
      border: 1px solid rgba(34,197,94,.4);
      color: var(--green);
    }}
    .status-alert {{
      background: rgba(245,158,11,.12);
      border: 1px solid rgba(245,158,11,.4);
      color: var(--yellow);
    }}

    /* ── Main ────────────────────────────────────────── */
    main {{ max-width: 1200px; margin: 0 auto; padding: 2rem 3rem; }}

    /* ── Stats cards ─────────────────────────────────── */
    .stats-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
      gap: 1rem;
      margin-bottom: 2rem;
    }}
    .stat-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 1.2rem 1.4rem;
      transition: transform .2s;
    }}
    .stat-card:hover {{ transform: translateY(-2px); }}
    .stat-label {{ font-size: .75rem; color: var(--muted);
                   text-transform: uppercase; letter-spacing: .8px; }}
    .stat-value {{ font-size: 2rem; font-weight: 700; margin-top: .2rem; }}
    .c-yellow  {{ color: var(--yellow);  }}
    .c-red     {{ color: var(--red);     }}
    .c-blue    {{ color: var(--blue);    }}
    .c-green   {{ color: var(--green);   }}
    .c-purple  {{ color: var(--purple);  }}

    /* ── Meta info ───────────────────────────────────── */
    .meta-bar {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 1rem 1.5rem;
      display: flex; flex-wrap: wrap; gap: 1.5rem;
      margin-bottom: 2rem;
      font-size: .8rem; color: var(--muted);
    }}
    .meta-bar strong {{ color: var(--text); font-size: .875rem; }}

    /* ── Section title ───────────────────────────────── */
    .section-title {{
      font-size: 1rem; font-weight: 600;
      color: var(--accent-lt);
      margin-bottom: 1rem;
      display: flex; align-items: center; gap: .5rem;
    }}
    .section-title::after {{
      content: "";
      flex: 1; height: 1px; background: var(--border);
    }}

    /* ── Table ───────────────────────────────────────── */
    .table-wrap {{
      overflow-x: auto;
      border-radius: 12px;
      border: 1px solid var(--border);
    }}
    table {{
      width: 100%; border-collapse: collapse;
      background: var(--surface);
    }}
    thead tr {{
      background: var(--surface2);
      border-bottom: 1px solid var(--border);
    }}
    th {{
      padding: .75rem 1rem; text-align: left;
      font-size: .7rem; text-transform: uppercase;
      letter-spacing: .8px; color: var(--muted);
      font-weight: 600;
    }}
    td {{
      padding: .85rem 1rem;
      border-bottom: 1px solid rgba(46,50,81,.6);
      vertical-align: middle;
    }}
    tr:last-child td {{ border-bottom: none; }}
    tr:hover td {{ background: rgba(99,102,241,.05); }}

    .path-cell .fname {{ font-weight: 600; font-size: .875rem; }}
    .path-cell .fpath {{ font-size: .7rem; color: var(--muted); margin-top: .15rem; }}

    .mono {{
      font-family: 'JetBrains Mono', monospace;
      font-size: .75rem; color: var(--muted);
    }}

    .badge {{
      display: inline-block; padding: .2rem .7rem;
      border-radius: 1rem; font-size: .7rem;
      font-weight: 700; letter-spacing: .5px;
      white-space: nowrap;
    }}

    .no-changes {{
      text-align: center; padding: 3rem;
      color: var(--green); font-size: 1rem; font-weight: 500;
    }}

    /* ── Footer ──────────────────────────────────────── */
    footer {{
      text-align: center; padding: 2rem;
      font-size: .75rem; color: var(--muted);
      border-top: 1px solid var(--border);
      margin-top: 3rem;
    }}

    /* ── Responsive ──────────────────────────────────── */
    @media (max-width: 640px) {{
      .header, main {{ padding: 1.5rem; }}
      .stats-grid {{ grid-template-columns: repeat(2, 1fr); }}
    }}
  </style>
</head>
<body>

  <!-- ── Header ─────────────────────────────────────────── -->
  <header class="header">
    <div class="header-inner">
      <div class="logo">🔒 File<span>Guard</span></div>
      <div class="subtitle">Integrity Check Report · Generated {generated_at}</div>
      <div class="status-banner {status_class}">{status_text}</div>
    </div>
  </header>

  <!-- ── Main content ───────────────────────────────────── -->
  <main>

    <!-- Stats -->
    <div class="stats-grid">
      <div class="stat-card">
        <div class="stat-label">Modified</div>
        <div class="stat-value c-yellow">{len(modified)}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Deleted</div>
        <div class="stat-value c-red">{len(deleted)}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">New Files</div>
        <div class="stat-value c-blue">{len(new)}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Renamed</div>
        <div class="stat-value c-purple">{len(renamed)}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Unchanged</div>
        <div class="stat-value c-green">{unchanged}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Total Changes</div>
        <div class="stat-value" style="color:var(--accent-lt);">{total_changes}</div>
      </div>
    </div>

    <!-- Meta -->
    <div class="meta-bar">
      <div>📁 Target directory<br /><strong>{target}</strong></div>
      <div>🕐 Check timestamp<br /><strong>{checked}</strong></div>
      <div>📄 Report generated<br /><strong>{generated_at}</strong></div>
    </div>

    <!-- Table -->
    <div class="section-title">Change Details</div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>File</th>
            <th>Change Type</th>
            <th>Old Hash (truncated)</th>
            <th>New Hash (truncated)</th>
            <th>Timestamp</th>
            <th>Size</th>
          </tr>
        </thead>
        <tbody>
          {rows}
        </tbody>
      </table>
    </div>

  </main>

  <!-- ── Footer ─────────────────────────────────────────── -->
  <footer>
    File Integrity Checker · SHA-256 · Ubuntu 22.04+
    · Report generated at {generated_at}
  </footer>

</body>
</html>"""
    return html


# ── CLI ──────────────────────────────────────────────────────
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate an HTML integrity-check report",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python3 reporter.py
  python3 reporter.py --output my_report.html
  python3 reporter.py --open
        """,
    )
    parser.add_argument(
        "--input", type=Path, default=LAST_CHECK,
        help="Path to last_check.json (default: database/last_check.json)",
    )
    parser.add_argument(
        "--output", type=str, default=None,
        help="Output HTML filename (saved to reports/)",
    )
    parser.add_argument(
        "--open", action="store_true",
        help="Open the report in the default browser after generating",
    )
    return parser.parse_args()


def main() -> None:
    args    = parse_args()
    results = load_results(args.input)

    # Build output filename
    ts_str   = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_name = args.output or f"report_{ts_str}.html"
    out_path = REPORTS_DIR / out_name

    html = build_html(results)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(html)

    # Also write a stable "latest" copy
    latest = REPORTS_DIR / "report.html"
    with open(latest, "w", encoding="utf-8") as fh:
        fh.write(html)

    print(f"{Fore.GREEN}✔  Report generated:{Style.RESET_ALL} {out_path}")
    print(f"   Latest copy  : {latest}")

    n_changes = (len(results.get("modified", [])) +
                 len(results.get("deleted",  [])) +
                 len(results.get("new",      [])) +
                 len(results.get("renamed",  [])))
    if n_changes:
        print(f"\n{Fore.YELLOW}⚠  {n_changes} change(s) found — review report.{Style.RESET_ALL}")
    else:
        print(f"\n{Fore.GREEN}✔  All files intact.{Style.RESET_ALL}")

    if args.open:
        webbrowser.open(out_path.as_uri())


if __name__ == "__main__":
    main()

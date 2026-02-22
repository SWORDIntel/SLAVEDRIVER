#!/usr/bin/env python3
"""
HIGHGRAVITY — Real-time monitoring dashboard.

Combines token state, LSP server status, network activity, and rate limit
events into a single terminal dashboard. Refreshes every 2 seconds.

Usage:
    python3 dashboard.py
    python3 dashboard.py --interval 5
    python3 dashboard.py --compact
"""

import argparse
import json
import os
import shutil
import signal
import sqlite3
import socket
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent.resolve()
# Findings are at repo root (parent of highgravity_api)
FINDINGS_DIR = SCRIPT_DIR.parent / "findings"
def _find_state_db():
    # Resolve correct home even when running as root/sudo
    candidates = []
    for env_var in ("SUDO_USER", "USER", "LOGNAME"):
        user = os.environ.get(env_var)
        if user and user != "root":
            candidates.append(Path(f"/home/{user}") / ".config" / "Antigravity" / "User" / "globalStorage" / "state.vscdb")
    candidates.append(Path.home() / ".config" / "Antigravity" / "User" / "globalStorage" / "state.vscdb")
    # glob fallback
    import glob as _glob
    for p in _glob.glob("/home/*/.config/Antigravity/User/globalStorage/state.vscdb"):
        candidates.append(Path(p))
    for p in candidates:
        if p.exists():
            return p
    return candidates[0] if candidates else Path("/nonexistent/state.vscdb")

STATE_DB = _find_state_db()

LS_PORTS = {"main": 39573, "secondary": 36213, "tertiary": 33615, "ag_main": 40561}
LANG_SERVER_NAME = "language_server_linux_x64"
ANTIGRAVITY_BIN = "antigravity"

# ANSI
RED    = "\033[31m"; GREEN  = "\033[32m"; YELLOW = "\033[33m"
CYAN   = "\033[36m"; MAGENTA= "\033[35m"; BOLD   = "\033[1m"
DIM    = "\033[2m";  RESET  = "\033[0m";  CLEAR  = "\033[2J\033[H"
BG_RED = "\033[41m"; BG_GRN = "\033[42m"; BG_YLW = "\033[43m"


def term_size():
    return shutil.get_terminal_size((120, 40))


def box(title, lines, width=60, color=CYAN):
    out = []
    title_str = f" {title} "
    bar = "─" * ((width - len(title_str)) // 2)
    out.append(f"{color}{bar}{BOLD}{title_str}{RESET}{color}{bar}{RESET}")
    for line in lines:
        out.append(f"  {line}")
    out.append(f"{color}{'─' * width}{RESET}")
    return out


def status_dot(ok):
    return f"{GREEN}●{RESET}" if ok else f"{RED}●{RESET}"


# ─── Data collectors ─────────────────────────────────────────────────────────

class TokenState:
    def __init__(self):
        self.name = ""; self.email = ""; self.tier = ""
        self.token_prefix = ""; self.token_hash = ""; self.token_len = 0
        self.models = []; self.last_change = None; self.change_count = 0
        self._prev_hash = ""
        self.error = None

    def refresh(self):
        if not STATE_DB.exists():
            self.error = "DB not found"
            return
        try:
            conn = sqlite3.connect(f"file:{STATE_DB}?mode=ro", uri=True)
            cur = conn.cursor()
            cur.execute("SELECT value FROM ItemTable WHERE key='antigravityAuthStatus'")
            row = cur.fetchone()
            conn.close()
            if not row:
                self.error = "No auth key"
                return
            data = json.loads(row[0])
            token = data.get("apiKey", "")
            self.name = data.get("name", "")
            self.email = data.get("email", "")
            self.token_len = len(token)
            self.token_prefix = token[:16] if token else ""

            import hashlib
            h = hashlib.sha256(token.encode()).hexdigest()[:12]
            if h != self._prev_hash:
                if self._prev_hash:
                    self.change_count += 1
                    self.last_change = datetime.now()
                self._prev_hash = h
            self.token_hash = h

            # Parse proto blob for tier/models
            blob_b64 = data.get("userStatusProtoBinaryBase64", "")
            if blob_b64:
                import base64
                blob = base64.b64decode(blob_b64)
                strings = []
                cur_s = bytearray()
                for b in blob:
                    if 0x20 <= b < 0x7f:
                        cur_s.append(b)
                    else:
                        if len(cur_s) >= 5:
                            strings.append(cur_s.decode("ascii", errors="replace"))
                        cur_s = bytearray()
                if len(cur_s) >= 5:
                    strings.append(cur_s.decode("ascii", errors="replace"))
                self.models = [s for s in strings if any(k in s.lower() for k in
                               ["gemini", "claude", "gpt", "flash", "sonnet", "opus"])][:4]
                for s in strings:
                    if s.startswith("g1-") or "tier" in s.lower():
                        self.tier = s
                        break
            self.error = None
        except Exception as e:
            self.error = str(e)[:50]


class ProcessState:
    def __init__(self):
        self.ag_pid = None; self.ls_pid = None
        self.ag_rss = ""; self.ls_rss = ""
        self.ls_ports_open = {}
        self.ag_uptime = ""

    def refresh(self):
        try:
            r = subprocess.run(["pgrep", "-f", ANTIGRAVITY_BIN], capture_output=True, text=True, timeout=2)
            pids = [int(p) for p in r.stdout.strip().split() if p.strip().isdigit()]
            self.ag_pid = pids[0] if pids else None
        except Exception:
            self.ag_pid = None

        try:
            r = subprocess.run(["pgrep", "-f", LANG_SERVER_NAME], capture_output=True, text=True, timeout=2)
            pids = [int(p) for p in r.stdout.strip().split() if p.strip().isdigit()]
            self.ls_pid = pids[0] if pids else None
        except Exception:
            self.ls_pid = None

        for name, port in LS_PORTS.items():
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(0.2)
                result = s.connect_ex(("127.0.0.1", port))
                s.close()
                self.ls_ports_open[port] = (result == 0)
            except Exception:
                self.ls_ports_open[port] = False

        if self.ls_pid:
            try:
                with open(f"/proc/{self.ls_pid}/status") as f:
                    for line in f:
                        if line.startswith("VmRSS:"):
                            kb = int(line.split()[1])
                            self.ls_rss = f"{kb//1024}MB"
                            break
            except Exception:
                self.ls_rss = "?"

        if self.ag_pid:
            try:
                with open(f"/proc/{self.ag_pid}/status") as f:
                    for line in f:
                        if line.startswith("VmRSS:"):
                            kb = int(line.split()[1])
                            self.ag_rss = f"{kb//1024}MB"
                            break
            except Exception:
                self.ag_rss = "?"


class FindingsState:
    def __init__(self):
        self.log_files = []
        self.token_events = 0
        self.rate_limit_events = 0
        self.last_scan = None

    def refresh(self):
        if not FINDINGS_DIR.exists():
            return
        logs = sorted(FINDINGS_DIR.glob("*.jsonl"), key=lambda f: f.stat().st_mtime, reverse=True)
        self.log_files = logs[:5]
        self.token_events = 0
        self.rate_limit_events = 0
        for log in logs[:3]:
            try:
                with open(log) as f:
                    for line in f:
                        try:
                            d = json.loads(line)
                            if d.get("event") == "token_change" or d.get("has_bearer"):
                                self.token_events += 1
                            if d.get("rate_limited") or d.get("rate_limit"):
                                self.rate_limit_events += 1
                        except Exception:
                            pass
            except Exception:
                pass
        self.last_scan = datetime.now()


# ─── Dashboard renderer ───────────────────────────────────────────────────────

class Dashboard:
    def __init__(self, interval=2, compact=False):
        self.interval = interval
        self.compact = compact
        self.running = True
        self.token = TokenState()
        self.procs = ProcessState()
        self.findings = FindingsState()
        self.start_time = time.time()
        self.refresh_count = 0

        signal.signal(signal.SIGINT, self._stop)
        signal.signal(signal.SIGTERM, self._stop)

    def _stop(self, *args):
        self.running = False
        print(f"\n{RESET}[*] Dashboard stopped.")
        sys.exit(0)

    def _collect(self):
        self.token.refresh()
        self.procs.refresh()
        if self.refresh_count % 5 == 0:
            self.findings.refresh()
        self.refresh_count += 1

    def _render(self):
        cols, rows = term_size()
        w = min(cols - 4, 120)
        half = w // 2 - 2
        now = datetime.now().strftime("%H:%M:%S")
        elapsed = int(time.time() - self.start_time)

        lines = []

        # Header
        title = f"  HIGHGRAVITY — Antigravity OAuth Debug Suite  "
        pad = (w - len(title)) // 2
        lines.append(f"{BOLD}{MAGENTA}{'═' * w}{RESET}")
        lines.append(f"{BOLD}{MAGENTA}{' ' * pad}{title}{' ' * pad}{RESET}")
        lines.append(f"{DIM}  {now}  |  uptime {elapsed}s  |  refresh #{self.refresh_count}{RESET}")
        lines.append(f"{BOLD}{MAGENTA}{'═' * w}{RESET}")
        lines.append("")

        # Row 1: Process status | Token status
        proc_lines = []
        ag_ok = self.procs.ag_pid is not None
        ls_ok = self.procs.ls_pid is not None
        proc_lines.append(f"{status_dot(ag_ok)} Antigravity  PID={self.procs.ag_pid or '—'}  RSS={self.procs.ag_rss or '—'}")
        proc_lines.append(f"{status_dot(ls_ok)} Lang Server  PID={self.procs.ls_pid or '—'}  RSS={self.procs.ls_rss or '—'}")
        proc_lines.append("")
        proc_lines.append(f"{BOLD}LSP Ports:{RESET}")
        for name, port in LS_PORTS.items():
            ok = self.procs.ls_ports_open.get(port, False)
            proc_lines.append(f"  {status_dot(ok)} :{port} ({name})")

        tok_lines = []
        if self.token.error:
            tok_lines.append(f"{RED}Error: {self.token.error}{RESET}")
        else:
            tok_lines.append(f"{BOLD}User:{RESET}  {self.token.name} <{self.token.email}>")
            tok_lines.append(f"{BOLD}Tier:{RESET}  {self.token.tier or 'unknown'}")
            tok_lines.append(f"{BOLD}Token:{RESET} {self.token.token_prefix}... ({self.token.token_len}c)")
            tok_lines.append(f"{BOLD}Hash:{RESET}  {self.token.token_hash}")
            change_str = f"{RED}{self.token.change_count} changes{RESET}" if self.token.change_count else f"{GREEN}stable{RESET}"
            tok_lines.append(f"{BOLD}Rotations:{RESET} {change_str}")
            if self.token.last_change:
                tok_lines.append(f"{BOLD}Last change:{RESET} {self.token.last_change.strftime('%H:%M:%S')}")
            if self.token.models:
                tok_lines.append(f"{BOLD}Models:{RESET}")
                for m in self.token.models[:3]:
                    tok_lines.append(f"  • {m[:40]}")

        # Side-by-side boxes
        proc_box = box("PROCESSES", proc_lines, half, CYAN)
        tok_box  = box("OAUTH TOKEN", tok_lines, half, YELLOW)
        max_h = max(len(proc_box), len(tok_box))
        proc_box += [""] * (max_h - len(proc_box))
        tok_box  += [""] * (max_h - len(tok_box))
        for l, r in zip(proc_box, tok_box):
            lines.append(f"{l:<{half+20}}  {r}")

        lines.append("")

        # Row 2: Findings / events
        ev_lines = []
        ev_lines.append(f"{BOLD}Log files:{RESET} {len(self.findings.log_files)} in findings/")
        ev_lines.append(f"{BOLD}Token events:{RESET}     {self.findings.token_events}")
        rl_color = RED if self.findings.rate_limit_events > 0 else GREEN
        ev_lines.append(f"{BOLD}Rate limit events:{RESET} {rl_color}{self.findings.rate_limit_events}{RESET}")
        if self.findings.log_files:
            ev_lines.append(f"{BOLD}Latest logs:{RESET}")
            for lf in self.findings.log_files[:3]:
                age = int(time.time() - lf.stat().st_mtime)
                ev_lines.append(f"  {DIM}{lf.name:<40} {age}s ago{RESET}")

        # Quick-start hints
        hint_lines = []
        hint_lines.append(f"{BOLD}Quick commands:{RESET}")
        hint_lines.append(f"  {CYAN}python3 token_monitor.py{RESET}          watch token")
        hint_lines.append(f"  {CYAN}python3 lsp_sniffer.py --probe{RESET}    probe LSP")
        hint_lines.append(f"  {CYAN}python3 lsp_sniffer.py --monitor{RESET}  live LSP")
        hint_lines.append(f"  {CYAN}python3 grpc_probe.py --survey{RESET}    rate limit map")
        hint_lines.append(f"  {CYAN}python3 attach_frida.py{RESET}           Go TLS hook")
        hint_lines.append(f"  {CYAN}./net_capture.sh{RESET}                  tshark capture")
        hint_lines.append(f"  {CYAN}./extension_decompile.sh{RESET}          extract JS")

        ev_box   = box("FINDINGS", ev_lines, half, GREEN)
        hint_box = box("TOOLS", hint_lines, half, MAGENTA)
        max_h = max(len(ev_box), len(hint_box))
        ev_box   += [""] * (max_h - len(ev_box))
        hint_box += [""] * (max_h - len(hint_box))
        for l, r in zip(ev_box, hint_box):
            lines.append(f"{l:<{half+20}}  {r}")

        lines.append("")
        lines.append(f"{DIM}  Press Ctrl+C to exit  |  Refresh: {self.interval}s{RESET}")

        return "\n".join(lines)

    def run(self):
        while self.running:
            self._collect()
            output = self._render()
            # Clear and redraw
            sys.stdout.write(CLEAR)
            sys.stdout.write(output)
            sys.stdout.write("\n")
            sys.stdout.flush()
            time.sleep(self.interval)


def main():
    parser = argparse.ArgumentParser(description="HIGHGRAVITY Dashboard")
    parser.add_argument("--interval", type=float, default=2.0, help="Refresh interval (seconds)")
    parser.add_argument("--compact", action="store_true", help="Compact mode")
    args = parser.parse_args()

    dash = Dashboard(interval=args.interval, compact=args.compact)
    dash.run()


if __name__ == "__main__":
    main()

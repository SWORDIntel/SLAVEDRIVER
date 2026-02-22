#!/usr/bin/env python3
"""
HIGHGRAVITY — CSRF Token Rotation Tracker.

Polls the running Antigravity language server process every N seconds,
records CSRF token + port changes, and logs them to findings/csrf_log.jsonl.

Detects:
  - New Antigravity LS process spawned (restart)
  - CSRF token rotation
  - Port reassignment
  - Workspace changes

Usage:
    python3 csrf_tracker.py                  # continuous watch (5s interval)
    python3 csrf_tracker.py --interval 2     # faster polling
    python3 csrf_tracker.py --once           # single snapshot
    python3 csrf_tracker.py --history        # print log history
"""

import argparse
import glob
import json
import os
import signal
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent.resolve()
FINDINGS_DIR = SCRIPT_DIR / "findings"
CSRF_LOG = FINDINGS_DIR / "csrf_log.jsonl"

GREEN  = "\033[32m"; RED    = "\033[31m"; YELLOW = "\033[33m"
CYAN   = "\033[36m"; BOLD   = "\033[1m";  DIM    = "\033[2m"; RESET  = "\033[0m"

ANTIGRAVITY_MARKERS = ["daily-cloudcode-pa.googleapis.com", "antigravity"]


def ts():
    return datetime.now(timezone.utc).isoformat()


def ts_local():
    return datetime.now().strftime("%H:%M:%S")


def discover_ls_processes():
    """Return list of dicts for all Antigravity LS processes."""
    results = []
    for cmdline_path in glob.glob("/proc/*/cmdline"):
        try:
            pid = int(cmdline_path.split("/")[2])
            with open(cmdline_path, "rb") as f:
                raw = f.read()
            args = [a.decode(errors="replace") for a in raw.split(b"\x00")]
            cmd = args[0]
            if "language_server_linux_x64" not in cmd:
                continue
            full = " ".join(args)
            if not any(m in full.lower() for m in ANTIGRAVITY_MARKERS):
                continue
            cfg = {"pid": pid}
            for i, a in enumerate(args):
                if a == "--csrf_token" and i + 1 < len(args):
                    cfg["csrf_token"] = args[i + 1]
                elif a == "--extension_server_port" and i + 1 < len(args):
                    cfg["extension_server_port"] = int(args[i + 1])
                elif a == "--cloud_code_endpoint" and i + 1 < len(args):
                    cfg["cloud_code_endpoint"] = args[i + 1]
                elif a == "--workspace_id" and i + 1 < len(args):
                    cfg["workspace_id"] = args[i + 1]
            results.append(cfg)
        except Exception:
            continue
    return results


def get_pid_ports(pid):
    """Get listening ports for a PID via ss."""
    ports = []
    try:
        r = subprocess.run(
            ["ss", "-tlnp", f"pid={pid}"],
            capture_output=True, text=True, timeout=3
        )
        for line in r.stdout.splitlines():
            if f"pid={pid}" not in line:
                continue
            parts = line.split()
            if len(parts) < 4:
                continue
            try:
                port = int(parts[3].rsplit(":", 1)[1])
                if port > 1024:
                    ports.append(port)
            except (ValueError, IndexError):
                continue
    except Exception:
        pass
    return sorted(ports)


def classify_port_quick(port):
    """Quick single-port classification."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.5)
        s.connect(("127.0.0.1", port))
        import struct
        frame = struct.pack(">BI", 0, 0)
        req = (f"POST /exa.language_server_pb.LanguageServerService/GetStatus HTTP/1.1\r\n"
               f"Host: 127.0.0.1:{port}\r\nContent-Type: application/grpc\r\n"
               f"Content-Length: {len(frame)}\r\nTE: trailers\r\n\r\n").encode() + frame
        s.sendall(req)
        resp = s.recv(128)
        s.close()
        if b"application/grpc" in resp:
            return "http_grpc"
        if b"HTTPS server" in resp or b"400 Bad" in resp:
            return "https_grpc"
    except Exception:
        pass
    return "lsp_or_other"


def snapshot():
    """Take a full snapshot of current Antigravity LS state."""
    procs = discover_ls_processes()
    if not procs:
        return None
    proc = sorted(procs, key=lambda p: p["pid"])[-1]
    pid = proc["pid"]
    ports = get_pid_ports(pid)
    port_types = {p: classify_port_quick(p) for p in ports}
    return {
        "ts": ts(),
        "pid": pid,
        "csrf_token": proc.get("csrf_token", ""),
        "extension_server_port": proc.get("extension_server_port"),
        "cloud_code_endpoint": proc.get("cloud_code_endpoint", ""),
        "workspace_id": proc.get("workspace_id", ""),
        "ports": port_types,
    }


def log_event(event_type, data, prev=None):
    FINDINGS_DIR.mkdir(parents=True, exist_ok=True)
    entry = {"event": event_type, "ts": ts(), **data}
    if prev:
        entry["prev"] = prev
    with open(CSRF_LOG, "a") as f:
        f.write(json.dumps(entry) + "\n")
    return entry


def print_snapshot(snap, label=""):
    csrf = snap.get("csrf_token", "")
    pid  = snap.get("pid", "?")
    ports = snap.get("ports", {})
    ext  = snap.get("extension_server_port", "?")
    ws   = snap.get("workspace_id", "")
    http_grpc  = next((p for p, t in ports.items() if t == "http_grpc"), "?")
    https_grpc = next((p for p, t in ports.items() if t == "https_grpc"), "?")
    lsp        = next((p for p, t in ports.items() if t == "lsp_or_other" and p != ext), "?")
    print(f"{BOLD}{label or ts_local()}{RESET}  PID={pid}")
    print(f"  CSRF:       {CYAN}{csrf}{RESET}")
    print(f"  ExtSrv:     :{ext}")
    print(f"  LSP:        :{lsp}  HTTP-gRPC:{http_grpc}  HTTPS-gRPC:{https_grpc}")
    if ws:
        print(f"  Workspace:  {DIM}{ws}{RESET}")


def watch(interval=5):
    print(f"{BOLD}HIGHGRAVITY — CSRF Tracker{RESET}  (interval={interval}s, log={CSRF_LOG})")
    print(f"Watching for Antigravity LS restarts and CSRF rotation...\n")

    prev = None
    rotation_count = 0
    restart_count  = 0

    def _stop(*_):
        print(f"\n[*] Stopped. Rotations={rotation_count} Restarts={restart_count}")
        sys.exit(0)
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    while True:
        curr = snapshot()

        if curr is None:
            if prev is not None:
                print(f"{RED}[{ts_local()}] Antigravity LS GONE (PID {prev['pid']} died){RESET}")
                log_event("ls_died", {"prev_pid": prev["pid"]})
                prev = None
            else:
                print(f"{DIM}[{ts_local()}] No Antigravity LS running...{RESET}")
            time.sleep(interval)
            continue

        if prev is None:
            # First sighting or came back after death
            label = f"{GREEN}[{ts_local()}] LS FOUND{RESET}"
            print_snapshot(curr, label)
            log_event("ls_found", curr)
            prev = curr
            time.sleep(interval)
            continue

        changed = []

        if curr["pid"] != prev["pid"]:
            restart_count += 1
            changed.append(f"PID {prev['pid']} → {curr['pid']}")

        if curr["csrf_token"] != prev["csrf_token"]:
            rotation_count += 1
            changed.append(f"CSRF rotated #{rotation_count}")

        if curr["extension_server_port"] != prev["extension_server_port"]:
            changed.append(f"ExtSrv {prev['extension_server_port']} → {curr['extension_server_port']}")

        if set(curr["ports"].keys()) != set(prev["ports"].keys()):
            changed.append(f"ports changed: {sorted(prev['ports'].keys())} → {sorted(curr['ports'].keys())}")

        if curr["workspace_id"] != prev["workspace_id"]:
            changed.append(f"workspace changed")

        if changed:
            event_type = "csrf_rotation" if any("CSRF" in c for c in changed) else \
                         "restart" if any("PID" in c for c in changed) else "change"
            print(f"\n{YELLOW}[{ts_local()}] CHANGE: {', '.join(changed)}{RESET}")
            print_snapshot(curr)
            log_event(event_type, curr, prev={"csrf_token": prev["csrf_token"], "pid": prev["pid"]})
            prev = curr
        else:
            print(f"{DIM}[{ts_local()}] stable  PID={curr['pid']}  CSRF={curr['csrf_token'][:8]}...{RESET}")

        time.sleep(interval)


def show_history():
    if not CSRF_LOG.exists():
        print("[!] No log yet — run without --history first")
        return
    events = []
    with open(CSRF_LOG) as f:
        for line in f:
            try:
                events.append(json.loads(line))
            except Exception:
                pass
    print(f"{BOLD}CSRF Log — {len(events)} events{RESET}")
    print(f"File: {CSRF_LOG}\n")
    for e in events:
        etype = e.get("event", "?")
        ets   = e.get("ts", "")[:19]
        csrf  = e.get("csrf_token", "")
        pid   = e.get("pid", "?")
        prev_csrf = (e.get("prev") or {}).get("csrf_token", "")
        color = YELLOW if "rotation" in etype or "restart" in etype else \
                RED if "died" in etype else GREEN
        print(f"  {color}{ets}  {etype:<20}{RESET}  PID={pid}  CSRF={csrf[:16]}...", end="")
        if prev_csrf and prev_csrf != csrf:
            print(f"  (was {prev_csrf[:16]}...)", end="")
        print()

    # Summary
    rotations = [e for e in events if e.get("event") == "csrf_rotation"]
    restarts  = [e for e in events if e.get("event") == "restart"]
    print(f"\n  Rotations: {len(rotations)}  Restarts: {len(restarts)}")
    if rotations:
        intervals = []
        for i in range(1, len(rotations)):
            try:
                from datetime import datetime
                t1 = datetime.fromisoformat(rotations[i-1]["ts"])
                t2 = datetime.fromisoformat(rotations[i]["ts"])
                intervals.append((t2 - t1).total_seconds())
            except Exception:
                pass
        if intervals:
            avg = sum(intervals) / len(intervals)
            print(f"  Avg rotation interval: {avg:.0f}s")


def main():
    parser = argparse.ArgumentParser(description="HIGHGRAVITY CSRF Tracker")
    parser.add_argument("--interval", type=float, default=5.0)
    parser.add_argument("--once", action="store_true", help="Single snapshot")
    parser.add_argument("--history", action="store_true", help="Show log history")
    args = parser.parse_args()

    if args.history:
        show_history()
        return

    if args.once:
        snap = snapshot()
        if snap:
            print_snapshot(snap, "Current")
            log_event("snapshot", snap)
        else:
            print("[!] No Antigravity LS running")
        return

    watch(args.interval)


if __name__ == "__main__":
    main()

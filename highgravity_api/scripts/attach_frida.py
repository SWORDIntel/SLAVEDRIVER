#!/usr/bin/env python3
"""
HIGHGRAVITY — Frida attach helper for Go TLS interception.

Auto-discovers the Antigravity language server process and attaches
the frida_go_tls_hook.js script to intercept plaintext gRPC traffic.

Usage:
    python3 attach_frida.py                     # auto-discover and attach
    python3 attach_frida.py --pid 12345         # attach to specific PID
    python3 attach_frida.py --log findings/     # save captured data to dir
"""

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent.resolve()
HOOK_SCRIPT = SCRIPT_DIR / "frida_go_tls_hook.js"
FINDINGS_DIR = SCRIPT_DIR.parent.parent / "findings"
LANG_SERVER_NAME = "language_server_linux_x64"


def find_lang_server_pid():
    """Find the Antigravity language server PID."""
    try:
        result = subprocess.run(
            ["pgrep", "-f", LANG_SERVER_NAME],
            capture_output=True, text=True, timeout=5
        )
        pids = [int(p.strip()) for p in result.stdout.strip().split("\n") if p.strip()]
        if not pids:
            return None
        if len(pids) > 1:
            print(f"[*] Found {len(pids)} language server processes: {pids}")
            print(f"[*] Using first PID: {pids[0]}")
        return pids[0]
    except Exception as e:
        print(f"[!] Error finding language server: {e}")
        return None


def get_process_info(pid):
    """Get process details for a PID."""
    info = {"pid": pid}
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            info["cmdline"] = f.read().replace(b"\x00", b" ").decode(errors="replace").strip()
        with open(f"/proc/{pid}/status", "r") as f:
            for line in f:
                if line.startswith("Name:"):
                    info["name"] = line.split(":", 1)[1].strip()
                elif line.startswith("VmRSS:"):
                    info["rss"] = line.split(":", 1)[1].strip()
                elif line.startswith("Threads:"):
                    info["threads"] = line.split(":", 1)[1].strip()
        # Get network connections
        result = subprocess.run(
            ["ss", "-tlnp", f"pid = {pid}"],
            capture_output=True, text=True, timeout=5
        )
        info["listeners"] = [l.strip() for l in result.stdout.strip().split("\n")[1:] if l.strip()]
    except Exception:
        pass
    return info


def attach_frida(pid, log_dir=None):
    """Attach Frida to the target process."""
    try:
        import frida
    except ImportError:
        print("[!] frida-tools not installed. Install with: pip install frida-tools")
        sys.exit(1)

    if not HOOK_SCRIPT.exists():
        print(f"[!] Hook script not found: {HOOK_SCRIPT}")
        sys.exit(1)

    hook_code = HOOK_SCRIPT.read_text()

    # Setup logging
    log_file = None
    if log_dir:
        log_path = Path(log_dir)
        log_path.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_file = open(log_path / f"frida_capture_{ts}.jsonl", "w")
        print(f"[*] Logging to: {log_file.name}")

    captured = {"writes": 0, "reads": 0, "tokens": [], "rate_limits": []}

    def on_message(message, data):
        """Handle messages from the Frida script."""
        if message["type"] == "send":
            payload = message["payload"]
            captured["writes" if payload.get("type") == "write" else "reads"] += 1

            if payload.get("has_bearer"):
                captured["tokens"].append(payload["timestamp"])
                print(f"\033[31m[!] OAuth token detected at {payload['timestamp']}\033[0m")

            if payload.get("rate_limit"):
                captured["rate_limits"].append({
                    "time": payload["timestamp"],
                    "indicators": payload["rate_limit"]
                })
                print(f"\033[31m[!] RATE LIMIT: {payload['rate_limit']} at {payload['timestamp']}\033[0m")

            if log_file:
                log_file.write(json.dumps(payload) + "\n")
                log_file.flush()

        elif message["type"] == "error":
            print(f"\033[31m[ERROR] {message['description']}\033[0m")
            if "stack" in message:
                print(message["stack"])

    print(f"[*] Attaching Frida to PID {pid}...")
    try:
        session = frida.attach(pid)
    except frida.ProcessNotFoundError:
        print(f"[!] Process {pid} not found. Is the language server running?")
        sys.exit(1)
    except frida.PermissionDeniedError:
        print(f"[!] Permission denied. Try: sudo python3 {sys.argv[0]}")
        sys.exit(1)

    script = session.create_script(hook_code)
    script.on("message", on_message)

    print("[*] Loading hook script...")
    script.load()
    print("[+] Hook active. Intercepting TLS traffic...")
    print("[*] Press Ctrl+C to detach and save results.\n")

    def signal_handler(sig, frame):
        print(f"\n[*] Detaching from PID {pid}...")
        print(f"[*] Captured: {captured['writes']} writes, {captured['reads']} reads")
        print(f"[*] Tokens seen: {len(captured['tokens'])}")
        print(f"[*] Rate limit events: {len(captured['rate_limits'])}")

        if log_file:
            # Write summary
            summary = {
                "summary": True,
                "pid": pid,
                "duration_s": (time.time() - start_time),
                "total_writes": captured["writes"],
                "total_reads": captured["reads"],
                "token_events": captured["tokens"],
                "rate_limit_events": captured["rate_limits"],
            }
            log_file.write(json.dumps(summary) + "\n")
            log_file.close()
            print(f"[*] Log saved: {log_file.name}")

        try:
            session.detach()
        except Exception:
            pass
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    start_time = time.time()

    # Keep alive
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        signal_handler(None, None)


def main():
    parser = argparse.ArgumentParser(description="HIGHGRAVITY Frida TLS attach helper")
    parser.add_argument("--pid", type=int, help="Target PID (auto-detect if not specified)")
    parser.add_argument("--log", type=str, default=str(FINDINGS_DIR),
                        help=f"Log directory (default: {FINDINGS_DIR})")
    parser.add_argument("--no-log", action="store_true", help="Disable file logging")
    parser.add_argument("--info", action="store_true", help="Show process info and exit")
    args = parser.parse_args()

    pid = args.pid
    if pid is None:
        print(f"[*] Searching for {LANG_SERVER_NAME}...")
        pid = find_lang_server_pid()
        if pid is None:
            print("[!] Language server not found. Is Antigravity running?")
            print(f"[!] Looking for process: {LANG_SERVER_NAME}")
            sys.exit(1)

    info = get_process_info(pid)
    print(f"[*] Target process:")
    print(f"    PID:     {info['pid']}")
    print(f"    Name:    {info.get('name', 'unknown')}")
    print(f"    RSS:     {info.get('rss', 'unknown')}")
    print(f"    Threads: {info.get('threads', 'unknown')}")
    if info.get("listeners"):
        print(f"    Listening:")
        for l in info["listeners"]:
            print(f"      {l}")
    print()

    if args.info:
        return

    log_dir = None if args.no_log else args.log
    attach_frida(pid, log_dir)


if __name__ == "__main__":
    main()

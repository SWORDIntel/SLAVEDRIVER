#!/usr/bin/env python3
"""
HIGHGRAVITY — OAuth token state monitor for Antigravity IDE.

Polls the Antigravity state database for OAuth token changes,
decodes the protobuf user status blob, and tracks token rotation.

Usage:
    python3 token_monitor.py                    # Default 5s polling
    python3 token_monitor.py --interval 2       # 2s polling
    python3 token_monitor.py --json             # JSON output
    python3 token_monitor.py --once             # Single snapshot
"""

import argparse
import base64
import hashlib
import json
import os
import signal
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent.resolve()
FINDINGS_DIR = SCRIPT_DIR / "findings"

def _find_state_db():
    import glob as _glob
    candidates = []
    for env_var in ("SUDO_USER", "USER", "LOGNAME"):
        user = os.environ.get(env_var)
        if user and user != "root":
            candidates.append(Path(f"/home/{user}") / ".config" / "Antigravity" / "User" / "globalStorage" / "state.vscdb")
    candidates.append(Path.home() / ".config" / "Antigravity" / "User" / "globalStorage" / "state.vscdb")
    for p in _glob.glob("/home/*/.config/Antigravity/User/globalStorage/state.vscdb"):
        candidates.append(Path(p))
    for p in candidates:
        if p.exists():
            return p
    return candidates[0] if candidates else Path("/nonexistent/state.vscdb")

STATE_DB = _find_state_db()
AUTH_KEY = "antigravityAuthStatus"
SETTINGS_KEY = "antigravityUserSettings.allUserSettings"
ANALYTICS_KEY = "antigravityAnalytics.lastUploadTime"

# ANSI colors
RED = "\033[31m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
CYAN = "\033[36m"
MAGENTA = "\033[35m"
BOLD = "\033[1m"
RESET = "\033[0m"


class TokenState:
    """Represents a snapshot of the OAuth token state."""

    def __init__(self, raw_json):
        self.raw = raw_json
        self.timestamp = datetime.now(timezone.utc)
        self.data = {}
        self.access_token = ""
        self.refresh_token = ""
        self.email = ""
        self.name = ""
        self.tier = ""
        self.models = []
        self.proto_blob = b""
        self._parse()

    def _parse(self):
        try:
            self.data = json.loads(self.raw) if isinstance(self.raw, str) else self.raw
        except (json.JSONDecodeError, TypeError):
            return

        self.access_token = self.data.get("apiKey", "")
        self.email = self.data.get("email", "")
        self.name = self.data.get("name", "")

        # Decode protobuf blob
        proto_b64 = self.data.get("userStatusProtoBinaryBase64", "")
        if proto_b64:
            try:
                self.proto_blob = base64.b64decode(proto_b64)
                self._parse_proto()
            except Exception:
                pass

    def _parse_proto(self):
        """Best-effort parse of the protobuf user status blob."""
        blob = self.proto_blob
        # Extract readable strings from the protobuf
        strings = []
        current = bytearray()
        for b in blob:
            if 0x20 <= b < 0x7f:
                current.append(b)
            else:
                if len(current) >= 4:
                    strings.append(current.decode("ascii", errors="replace"))
                current = bytearray()
        if len(current) >= 4:
            strings.append(current.decode("ascii", errors="replace"))

        # Extract model names
        self.models = [s for s in strings if any(k in s.lower() for k in
                       ["gemini", "claude", "gpt", "flash", "sonnet", "opus"])]

        # Extract tier
        for s in strings:
            if "tier" in s.lower() or "pro" in s.lower() or "ultra" in s.lower():
                self.tier = s
                break
        if not self.tier:
            # Search for known tier patterns
            for s in strings:
                if s.startswith("g1-"):
                    self.tier = s
                    break

    @property
    def token_hash(self):
        if not self.access_token:
            return "none"
        return hashlib.sha256(self.access_token.encode()).hexdigest()[:16]

    @property
    def token_prefix(self):
        if not self.access_token:
            return "none"
        return self.access_token[:20]

    @property
    def token_suffix(self):
        if not self.access_token:
            return "none"
        return self.access_token[-8:]

    @property
    def token_length(self):
        return len(self.access_token)

    def to_dict(self):
        return {
            "timestamp": self.timestamp.isoformat(),
            "name": self.name,
            "email": self.email,
            "token_hash": self.token_hash,
            "token_prefix": self.token_prefix,
            "token_length": self.token_length,
            "tier": self.tier,
            "models": self.models,
            "proto_size": len(self.proto_blob),
        }

    def summary(self):
        return (
            f"Token: {self.token_prefix}...{self.token_suffix} "
            f"({self.token_length} chars, hash={self.token_hash})"
        )


class TokenMonitor:
    """Monitors the Antigravity OAuth token state over time."""

    def __init__(self, interval=5, json_mode=False, log_dir=None):
        self.interval = interval
        self.json_mode = json_mode
        self.log_dir = Path(log_dir) if log_dir else FINDINGS_DIR
        self.log_dir.mkdir(parents=True, exist_ok=True)

        self.history = []
        self.token_changes = []
        self.start_time = time.time()
        self.running = True

        # Log file
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.log_file = open(self.log_dir / f"token_monitor_{ts}.jsonl", "w")

        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

    def _signal_handler(self, sig, frame):
        self.running = False
        self._print_summary()
        self.log_file.close()
        sys.exit(0)

    def read_state(self):
        """Read the current auth state from the SQLite database."""
        if not STATE_DB.exists():
            return None

        try:
            # Open read-only to avoid locking issues with the running app
            conn = sqlite3.connect(f"file:{STATE_DB}?mode=ro", uri=True)
            cursor = conn.cursor()
            cursor.execute("SELECT value FROM ItemTable WHERE key = ?", (AUTH_KEY,))
            row = cursor.fetchone()
            conn.close()
            if row:
                return TokenState(row[0])
        except sqlite3.OperationalError as e:
            if "database is locked" in str(e):
                # Retry after brief delay
                time.sleep(0.1)
                try:
                    conn = sqlite3.connect(f"file:{STATE_DB}?mode=ro", uri=True)
                    cursor = conn.cursor()
                    cursor.execute("SELECT value FROM ItemTable WHERE key = ?", (AUTH_KEY,))
                    row = cursor.fetchone()
                    conn.close()
                    if row:
                        return TokenState(row[0])
                except Exception:
                    pass
            else:
                self._print(f"[!] DB error: {e}", RED)
        except Exception as e:
            self._print(f"[!] Error: {e}", RED)
        return None

    def _print(self, msg, color=""):
        if not self.json_mode:
            ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
            print(f"{color}[{ts}] {msg}{RESET}")

    def _log(self, data):
        self.log_file.write(json.dumps(data) + "\n")
        self.log_file.flush()

    def check_change(self, state):
        """Check if the token has changed since last poll."""
        if not self.history:
            return True  # First reading is always a "change"

        last = self.history[-1]
        if state.token_hash != last.token_hash:
            return True
        return False

    def snapshot(self):
        """Take a single snapshot of the token state."""
        state = self.read_state()
        if state is None:
            self._print("No auth state found in database", RED)
            return None

        if self.json_mode:
            print(json.dumps(state.to_dict(), indent=2))
        else:
            print(f"\n{BOLD}=== HIGHGRAVITY Token Snapshot ==={RESET}")
            print(f"  {BOLD}User:{RESET}    {state.name} <{state.email}>")
            print(f"  {BOLD}Token:{RESET}   {state.token_prefix}...{state.token_suffix}")
            print(f"  {BOLD}Length:{RESET}  {state.token_length} chars")
            print(f"  {BOLD}Hash:{RESET}    {state.token_hash}")
            print(f"  {BOLD}Tier:{RESET}    {state.tier or 'unknown'}")
            print(f"  {BOLD}Models:{RESET}  {', '.join(state.models) or 'none parsed'}")
            print(f"  {BOLD}Proto:{RESET}   {len(state.proto_blob)} bytes")
            print(f"  {BOLD}Time:{RESET}    {state.timestamp.isoformat()}")
            print()

        return state

    def run(self):
        """Main monitoring loop."""
        self._print(f"HIGHGRAVITY Token Monitor", GREEN)
        self._print(f"Database: {STATE_DB}", CYAN)
        self._print(f"Interval: {self.interval}s", CYAN)
        self._print(f"Log: {self.log_file.name}", CYAN)
        self._print(f"Press Ctrl+C to stop\n", YELLOW)

        while self.running:
            state = self.read_state()
            if state is None:
                self._print("No auth state — waiting...", YELLOW)
                time.sleep(self.interval)
                continue

            changed = self.check_change(state)
            self.history.append(state)

            if changed:
                self.token_changes.append(state)
                elapsed = time.time() - self.start_time

                if len(self.token_changes) == 1:
                    self._print(f"Initial token: {state.summary()}", GREEN)
                    self._print(f"  User: {state.name} <{state.email}>", CYAN)
                    self._print(f"  Tier: {state.tier}", CYAN)
                    self._print(f"  Models: {', '.join(state.models[:3])}", CYAN)
                else:
                    prev = self.token_changes[-2]
                    interval = (state.timestamp - prev.timestamp).total_seconds()
                    self._print(
                        f"TOKEN CHANGED after {interval:.1f}s! "
                        f"{prev.token_hash} → {state.token_hash}",
                        RED
                    )
                    self._print(f"  New: {state.summary()}", YELLOW)
                    self._print(f"  Total changes: {len(self.token_changes)}", YELLOW)
                    self._print(f"  Elapsed: {elapsed:.1f}s", YELLOW)

                self._log({
                    "event": "token_change",
                    "change_number": len(self.token_changes),
                    "elapsed_s": elapsed,
                    **state.to_dict()
                })

                if self.json_mode:
                    print(json.dumps({
                        "event": "change",
                        "change_number": len(self.token_changes),
                        **state.to_dict()
                    }))
            else:
                # Periodic heartbeat every 10 polls
                if len(self.history) % 10 == 0:
                    self._print(
                        f"Heartbeat: {len(self.history)} polls, "
                        f"{len(self.token_changes)} changes, "
                        f"token={state.token_hash}",
                        CYAN
                    )

            time.sleep(self.interval)

    def _print_summary(self):
        elapsed = time.time() - self.start_time
        print(f"\n{BOLD}=== Token Monitor Summary ==={RESET}")
        print(f"  Duration:      {elapsed:.1f}s")
        print(f"  Total polls:   {len(self.history)}")
        print(f"  Token changes: {len(self.token_changes)}")

        if len(self.token_changes) > 1:
            intervals = []
            for i in range(1, len(self.token_changes)):
                dt = (self.token_changes[i].timestamp - self.token_changes[i-1].timestamp).total_seconds()
                intervals.append(dt)
            avg_interval = sum(intervals) / len(intervals) if intervals else 0
            print(f"  Avg rotation:  {avg_interval:.1f}s")
            print(f"  Min rotation:  {min(intervals):.1f}s")
            print(f"  Max rotation:  {max(intervals):.1f}s")

        print(f"  Log file:      {self.log_file.name}")

        # Save summary
        summary = {
            "summary": True,
            "duration_s": elapsed,
            "total_polls": len(self.history),
            "token_changes": len(self.token_changes),
            "changes": [tc.to_dict() for tc in self.token_changes],
        }
        self._log(summary)


def main():
    global STATE_DB
    parser = argparse.ArgumentParser(description="HIGHGRAVITY OAuth Token Monitor")
    parser.add_argument("--interval", type=float, default=5.0, help="Poll interval in seconds")
    parser.add_argument("--json", action="store_true", help="JSON output mode")
    parser.add_argument("--once", action="store_true", help="Single snapshot and exit")
    parser.add_argument("--log-dir", type=str, default=str(FINDINGS_DIR), help="Log directory")
    parser.add_argument("--db", type=str, default=str(STATE_DB), help="Override state DB path")
    args = parser.parse_args()

    STATE_DB = Path(args.db)

    if args.once:
        monitor = TokenMonitor(json_mode=args.json, log_dir=args.log_dir)
        monitor.snapshot()
        monitor.log_file.close()
        return

    monitor = TokenMonitor(
        interval=args.interval,
        json_mode=args.json,
        log_dir=args.log_dir,
    )
    monitor.run()


if __name__ == "__main__":
    main()

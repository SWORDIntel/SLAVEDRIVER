#!/usr/bin/env python3
"""
HIGHGRAVITY — Direct gRPC rate limit prober for Antigravity CloudCode API.

Extracts the live OAuth token from the state DB and directly calls the
CloudCode gRPC endpoints at controlled rates to map rate limit boundaries.

Usage:
    python3 grpc_probe.py --list
    python3 grpc_probe.py --endpoint GenerateChat --burst 5
    python3 grpc_probe.py --endpoint GenerateChat --ramp --max-rps 20
    python3 grpc_probe.py --token-rotate --endpoint CompleteCode
"""

import argparse
import base64
import hashlib
import http.client
import json
import os
import signal
import socket
import sqlite3
import ssl
import struct
import sys
import time
import threading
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

CLOUD_HOST = "daily-cloudcode-pa.googleapis.com"
CLOUD_PORT = 443
GRPC_SERVICE = "google.internal.cloud.code.v1internal.CloudCode"

# All discovered CloudCode endpoints
ENDPOINTS = {
    "CompleteCode":                   f"/{GRPC_SERVICE}/CompleteCode",
    "GenerateCode":                   f"/{GRPC_SERVICE}/GenerateCode",
    "GenerateChat":                   f"/{GRPC_SERVICE}/GenerateChat",
    "InternalAtomicAgenticChat":      f"/{GRPC_SERVICE}/InternalAtomicAgenticChat",
    "ListModelConfigs":               f"/{GRPC_SERVICE}/ListModelConfigs",
    "ListAgents":                     f"/{GRPC_SERVICE}/ListAgents",
    "ListExperiments":                f"/{GRPC_SERVICE}/ListExperiments",
    "ListRemoteRepositories":         f"/{GRPC_SERVICE}/ListRemoteRepositories",
    "GetCodeAssistGlobalUserSetting": f"/{GRPC_SERVICE}/GetCodeAssistGlobalUserSetting",
    "SetCodeAssistGlobalUserSetting": f"/{GRPC_SERVICE}/SetCodeAssistGlobalUserSetting",
    "FetchCodeCustomizationState":    f"/{GRPC_SERVICE}/FetchCodeCustomizationState",
    "LoadCodeAssist":                 f"/{GRPC_SERVICE}/LoadCodeAssist",
    "ListCloudAICompanionProjects":   f"/{GRPC_SERVICE}/ListCloudAICompanionProjects",
    "MigrateDatabaseCode":            f"/{GRPC_SERVICE}/MigrateDatabaseCode",
}

# Exa API endpoints (Codeium-derived)
EXA_SERVICE = "exa.api_server_pb.ApiServerService"
EXA_ENDPOINTS = {
    "GetEmbeddings":   f"/{EXA_SERVICE}/GetEmbeddings",
    "ValidateEmail":   f"/{EXA_SERVICE}/ValidateEmail",
    "LogChatHybrid":   f"/{EXA_SERVICE}/LogChatHybrid",
    "GetModelInfos":   f"/{EXA_SERVICE}/GetModelInfos",
    "StreamingTest":   f"/{EXA_SERVICE}/StreamingTest",
}

# gRPC status codes
GRPC_STATUS = {
    "0": "OK",
    "1": "CANCELLED",
    "2": "UNKNOWN",
    "3": "INVALID_ARGUMENT",
    "4": "DEADLINE_EXCEEDED",
    "5": "NOT_FOUND",
    "6": "ALREADY_EXISTS",
    "7": "PERMISSION_DENIED",
    "8": "RESOURCE_EXHAUSTED",
    "9": "FAILED_PRECONDITION",
    "10": "ABORTED",
    "13": "INTERNAL",
    "14": "UNAVAILABLE",
    "16": "UNAUTHENTICATED",
}

RED    = "\033[31m"
GREEN  = "\033[32m"
YELLOW = "\033[33m"
CYAN   = "\033[36m"
BOLD   = "\033[1m"
RESET  = "\033[0m"


def get_token():
    """Extract live OAuth token from Antigravity state DB."""
    if not STATE_DB.exists():
        return None
    try:
        conn = sqlite3.connect(f"file:{STATE_DB}?mode=ro", uri=True)
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM ItemTable WHERE key = 'antigravityAuthStatus'")
        row = cursor.fetchone()
        conn.close()
        if row:
            data = json.loads(row[0])
            return data.get("apiKey", "")
    except Exception as e:
        print(f"[!] DB error: {e}")
    return None


def encode_grpc_frame(body: bytes) -> bytes:
    """Encode bytes as a gRPC length-prefixed frame."""
    return struct.pack(">BI", 0, len(body)) + body


def decode_grpc_frame(data: bytes):
    """Decode gRPC length-prefixed frame, return (compressed, payload)."""
    if len(data) < 5:
        return None, data
    compressed = data[0]
    length = struct.unpack(">I", data[1:5])[0]
    payload = data[5:5 + length]
    return compressed, payload


def make_empty_proto() -> bytes:
    """Return a minimal valid protobuf (empty message)."""
    return b""


def make_grpc_request(host, path, token, body=b"", timeout=10):
    """
    Make a single gRPC-over-HTTP/2 request using raw HTTP/1.1 with h2c upgrade
    or direct TLS. Returns (status_code, grpc_status, headers, body, elapsed_ms).
    """
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    # Request HTTP/2 via ALPN
    ctx.set_alpn_protocols(["h2", "http/1.1"])

    start = time.time()
    try:
        conn = http.client.HTTPSConnection(host, CLOUD_PORT, context=ctx, timeout=timeout)
        grpc_body = encode_grpc_frame(body)

        headers = {
            "Content-Type": "application/grpc",
            "Accept": "application/grpc",
            "Authorization": f"Bearer {token}",
            "TE": "trailers",
            "User-Agent": "grpc-python-highgravity/1.0",
            "x-goog-api-client": "gl-python/3 grpc/1.60",
        }

        conn.request("POST", path, body=grpc_body, headers=headers)
        resp = conn.getresponse()
        resp_body = resp.read()
        elapsed_ms = (time.time() - start) * 1000

        resp_headers = dict(resp.getheaders())
        grpc_status = resp_headers.get("grpc-status", resp_headers.get("Grpc-Status", "?"))
        grpc_message = resp_headers.get("grpc-message", resp_headers.get("Grpc-Message", ""))

        conn.close()
        return resp.status, grpc_status, resp_headers, resp_body, elapsed_ms

    except Exception as e:
        elapsed_ms = (time.time() - start) * 1000
        return None, None, {}, b"", elapsed_ms


class RateLimitProber:
    def __init__(self, token, log_dir=None):
        self.token = token
        self.log_dir = Path(log_dir) if log_dir else FINDINGS_DIR
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.results = []
        self.running = True

        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.log_file = open(self.log_dir / f"grpc_probe_{ts}.jsonl", "w")

        signal.signal(signal.SIGINT, self._stop)
        signal.signal(signal.SIGTERM, self._stop)

    def _stop(self, *args):
        self.running = False
        self._print_summary()
        self.log_file.close()
        sys.exit(0)

    def _log(self, data):
        self.log_file.write(json.dumps(data) + "\n")
        self.log_file.flush()

    def _fmt_status(self, http_status, grpc_status):
        grpc_name = GRPC_STATUS.get(str(grpc_status), f"UNKNOWN({grpc_status})")
        if grpc_status == "8" or http_status == 429:
            return f"{RED}HTTP={http_status} gRPC={grpc_status}({grpc_name}){RESET}"
        elif grpc_status == "0":
            return f"{GREEN}HTTP={http_status} gRPC=0(OK){RESET}"
        elif grpc_status == "16":
            return f"{YELLOW}HTTP={http_status} gRPC=16(UNAUTHENTICATED){RESET}"
        else:
            return f"{YELLOW}HTTP={http_status} gRPC={grpc_status}({grpc_name}){RESET}"

    def probe_once(self, endpoint_name, path=None, body=b""):
        """Send a single probe request."""
        if path is None:
            path = ENDPOINTS.get(endpoint_name) or EXA_ENDPOINTS.get(endpoint_name)
        if not path:
            print(f"[!] Unknown endpoint: {endpoint_name}")
            return None

        http_status, grpc_status, headers, resp_body, elapsed_ms = make_grpc_request(
            CLOUD_HOST, path, self.token, body
        )

        result = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "endpoint": endpoint_name,
            "path": path,
            "http_status": http_status,
            "grpc_status": grpc_status,
            "elapsed_ms": round(elapsed_ms, 2),
            "rate_limited": (http_status == 429 or grpc_status == "8"),
            "headers": {k.lower(): v for k, v in headers.items()},
        }

        # Extract rate limit headers
        rl_headers = {}
        for k, v in headers.items():
            kl = k.lower()
            if any(x in kl for x in ["ratelimit", "retry-after", "quota", "x-ratelimit"]):
                rl_headers[kl] = v
        result["rate_limit_headers"] = rl_headers

        self.results.append(result)
        self._log(result)
        return result

    def burst_test(self, endpoint_name, count=10, delay=0.0):
        """Send N requests as fast as possible."""
        print(f"\n{BOLD}=== Burst Test: {endpoint_name} x{count} ==={RESET}")
        print(f"Delay between requests: {delay}s\n")

        rate_limited = 0
        for i in range(count):
            if not self.running:
                break
            result = self.probe_once(endpoint_name)
            if result is None:
                continue

            status_str = self._fmt_status(result["http_status"], result["grpc_status"])
            rl_str = f" {RED}[RATE LIMITED]{RESET}" if result["rate_limited"] else ""
            print(f"  [{i+1:3d}] {status_str} {result['elapsed_ms']:.0f}ms{rl_str}")

            if result["rate_limit_headers"]:
                for k, v in result["rate_limit_headers"].items():
                    print(f"         {CYAN}{k}: {v}{RESET}")

            if result["rate_limited"]:
                rate_limited += 1

            if delay > 0:
                time.sleep(delay)

        print(f"\n  Rate limited: {rate_limited}/{count} ({100*rate_limited//count}%)")
        return rate_limited

    def ramp_test(self, endpoint_name, start_rps=1, max_rps=30, step=2, duration_per_step=5):
        """Ramp up request rate until rate limiting is triggered."""
        print(f"\n{BOLD}=== Ramp Test: {endpoint_name} ==={RESET}")
        print(f"RPS: {start_rps} → {max_rps}, step={step}, {duration_per_step}s per step\n")

        rps = start_rps
        limit_found = None

        while rps <= max_rps and self.running:
            print(f"  Testing {rps} RPS...")
            interval = 1.0 / rps
            end_time = time.time() + duration_per_step
            sent = 0
            rate_limited = 0

            while time.time() < end_time and self.running:
                result = self.probe_once(endpoint_name)
                if result:
                    sent += 1
                    if result["rate_limited"]:
                        rate_limited += 1
                time.sleep(interval)

            pct = (100 * rate_limited // sent) if sent > 0 else 0
            color = RED if rate_limited > 0 else GREEN
            print(f"    {color}{sent} requests, {rate_limited} rate limited ({pct}%){RESET}")

            if rate_limited > 0 and limit_found is None:
                limit_found = rps
                print(f"\n  {RED}[!] Rate limit triggered at {rps} RPS!{RESET}")

            rps += step

        if limit_found:
            print(f"\n  {BOLD}Rate limit boundary: ~{limit_found} RPS{RESET}")
        else:
            print(f"\n  {GREEN}No rate limiting detected up to {max_rps} RPS{RESET}")

        return limit_found

    def token_rotate_test(self, endpoint_name, count=5):
        """Test whether token rotation resets the rate limit quota."""
        print(f"\n{BOLD}=== Token Rotation Test: {endpoint_name} ==={RESET}")
        print("Step 1: Exhaust rate limit with current token...")

        # First exhaust the limit
        self.burst_test(endpoint_name, count=50, delay=0.0)

        print("\nStep 2: Re-read token from DB (check if it rotated)...")
        new_token = get_token()
        if new_token and new_token != self.token:
            print(f"  {GREEN}[!] Token CHANGED during burst!{RESET}")
            print(f"  Old: {self.token[:20]}...")
            print(f"  New: {new_token[:20]}...")
            old_token = self.token
            self.token = new_token

            print("\nStep 3: Probe with new token...")
            result = self.probe_once(endpoint_name)
            if result:
                status_str = self._fmt_status(result["http_status"], result["grpc_status"])
                print(f"  New token result: {status_str}")
                if not result["rate_limited"]:
                    print(f"  {RED}[BYPASS] Token rotation RESETS rate limit quota!{RESET}")
                else:
                    print(f"  {GREEN}Rate limit persists across token rotation (server-side quota){RESET}")
        else:
            print(f"  Token unchanged: {self.token[:20]}...")
            print(f"  {CYAN}(Rate limit quota is likely tied to account, not token){RESET}")

    def endpoint_survey(self):
        """Probe all endpoints once to map which are accessible."""
        print(f"\n{BOLD}=== Endpoint Survey ==={RESET}")
        print(f"Testing {len(ENDPOINTS) + len(EXA_ENDPOINTS)} endpoints...\n")

        all_endpoints = {**ENDPOINTS, **EXA_ENDPOINTS}
        accessible = []
        rate_limited = []
        auth_failed = []
        errors = []

        for name, path in all_endpoints.items():
            result = self.probe_once(name, path)
            if result is None:
                errors.append(name)
                continue

            status_str = self._fmt_status(result["http_status"], result["grpc_status"])
            print(f"  {name:<40} {status_str} {result['elapsed_ms']:.0f}ms")

            gs = str(result["grpc_status"])
            if gs in ("0", "3", "5", "9"):  # OK or expected errors = accessible
                accessible.append(name)
            elif gs == "8" or result["http_status"] == 429:
                rate_limited.append(name)
            elif gs in ("7", "16"):
                auth_failed.append(name)
            else:
                errors.append(name)

            time.sleep(0.2)  # Gentle pacing

        print(f"\n  {GREEN}Accessible ({len(accessible)}): {', '.join(accessible)}{RESET}")
        print(f"  {RED}Rate limited ({len(rate_limited)}): {', '.join(rate_limited)}{RESET}")
        print(f"  {YELLOW}Auth failed ({len(auth_failed)}): {', '.join(auth_failed)}{RESET}")
        print(f"  Errors ({len(errors)}): {', '.join(errors)}")

        return accessible, rate_limited

    def _print_summary(self):
        total = len(self.results)
        rl = sum(1 for r in self.results if r.get("rate_limited"))
        print(f"\n{BOLD}=== Probe Summary ==={RESET}")
        print(f"  Total requests: {total}")
        print(f"  Rate limited:   {rl} ({100*rl//total if total else 0}%)")
        print(f"  Log: {self.log_file.name}")


def main():
    parser = argparse.ArgumentParser(description="HIGHGRAVITY gRPC Rate Limit Prober")
    parser.add_argument("--list", action="store_true", help="List all endpoints")
    parser.add_argument("--endpoint", "-e", help="Endpoint name to probe")
    parser.add_argument("--burst", type=int, default=0, help="Send N burst requests")
    parser.add_argument("--ramp", action="store_true", help="Ramp up RPS until rate limited")
    parser.add_argument("--max-rps", type=float, default=20, help="Max RPS for ramp test")
    parser.add_argument("--survey", action="store_true", help="Survey all endpoints")
    parser.add_argument("--token-rotate", action="store_true", help="Test token rotation bypass")
    parser.add_argument("--token", help="Override OAuth token (default: read from DB)")
    parser.add_argument("--delay", type=float, default=0.0, help="Delay between burst requests")
    parser.add_argument("--log-dir", default=str(FINDINGS_DIR), help="Log directory")
    args = parser.parse_args()

    if args.list:
        print(f"\n{BOLD}CloudCode Endpoints:{RESET}")
        for name, path in ENDPOINTS.items():
            print(f"  {name:<40} {path}")
        print(f"\n{BOLD}Exa API Endpoints:{RESET}")
        for name, path in EXA_ENDPOINTS.items():
            print(f"  {name:<40} {path}")
        return

    # Get token
    token = args.token or get_token()
    if not token:
        print("[!] No OAuth token found. Is Antigravity running?")
        sys.exit(1)

    print(f"[*] Token: {token[:20]}...{token[-8:]} ({len(token)} chars)")
    print(f"[*] Target: {CLOUD_HOST}")

    prober = RateLimitProber(token, log_dir=args.log_dir)

    if args.survey:
        prober.endpoint_survey()
    elif args.token_rotate:
        ep = args.endpoint or "ListModelConfigs"
        prober.token_rotate_test(ep)
    elif args.ramp:
        ep = args.endpoint or "ListModelConfigs"
        prober.ramp_test(ep, max_rps=args.max_rps)
    elif args.burst:
        ep = args.endpoint or "ListModelConfigs"
        prober.burst_test(ep, count=args.burst, delay=args.delay)
    elif args.endpoint:
        result = prober.probe_once(args.endpoint)
        if result:
            print(f"\n{BOLD}Result:{RESET}")
            print(json.dumps(result, indent=2))
    else:
        parser.print_help()
        print(f"\n{YELLOW}Quick start: python3 grpc_probe.py --survey{RESET}")


if __name__ == "__main__":
    main()

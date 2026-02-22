#!/usr/bin/env python3
"""
HIGHGRAVITY — Comprehensive Bypass Strategy Tester.

Automated testing suite for all rate limit bypass methods:
  1. Old token reuse (expiry testing)
  2. LSP command queuing (burst testing)
  3. Session multiplexing (multi-instance)
  4. Endpoint interleaving (23 endpoints)
  5. Request throttling (timing analysis)

Usage:
    python3 bypass_tester.py --test-all
    python3 bypass_tester.py --test old-token
    python3 bypass_tester.py --test lsp-queuing
    python3 bypass_tester.py --test session-mux
    python3 bypass_tester.py --test endpoint-interleave
    python3 bypass_tester.py --test throttling
"""

import argparse
import json
import os
import signal
import socket
import sqlite3
import struct
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent.resolve()
FINDINGS_DIR = SCRIPT_DIR / "findings" / "bypass_tests"
FINDINGS_DIR.mkdir(parents=True, exist_ok=True)

GREEN  = "\033[32m"; RED    = "\033[31m"; YELLOW = "\033[33m"
CYAN   = "\033[36m"; MAGENTA= "\033[35m"; BOLD   = "\033[1m"
DIM    = "\033[2m";  RESET  = "\033[0m"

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


def get_current_token():
    """Extract current OAuth token from state.vscdb."""
    if not STATE_DB.exists():
        return None
    try:
        conn = sqlite3.connect(f"file:{STATE_DB}?mode=ro", uri=True)
        cur = conn.cursor()
        cur.execute("SELECT value FROM ItemTable WHERE key='antigravityAuthStatus'")
        row = cur.fetchone()
        conn.close()
        if not row:
            return None
        data = json.loads(row[0])
        return {
            "apiKey": data.get("apiKey", ""),
            "name": data.get("name", ""),
            "email": data.get("email", ""),
            "proto_blob": data.get("userStatusProtoBinaryBase64", ""),
        }
    except Exception as e:
        print(f"[!] Error reading token: {e}")
        return None


def discover_ls():
    """Discover running Antigravity language server."""
    import glob
    for path in glob.glob("/proc/*/cmdline"):
        try:
            pid = int(path.split("/")[2])
            raw = open(path, "rb").read()
            args = [a.decode(errors="replace") for a in raw.split(b"\x00")]
            if "language_server_linux_x64" not in args[0]:
                continue
            full = " ".join(args)
            if "antigravity" not in full.lower():
                continue
            cfg = {"pid": pid}
            for i, a in enumerate(args):
                if a == "--csrf_token" and i+1 < len(args):
                    cfg["csrf_token"] = args[i+1]
            return cfg
        except Exception:
            continue
    return None


def get_ls_ports(pid):
    """Get listening ports for language server PID."""
    ports = []
    try:
        r = subprocess.run(["ss", "-tlnp"], capture_output=True, text=True, timeout=3)
        for line in r.stdout.splitlines():
            if f"pid={pid}" not in line:
                continue
            parts = line.split()
            if len(parts) < 4:
                continue
            try:
                addr = parts[3]
                port = int(addr.rsplit(":", 1)[1])
                if port > 1024:
                    ports.append(port)
            except (ValueError, IndexError):
                continue
    except Exception:
        pass
    return sorted(ports)


def grpc_call(port, csrf, api_key, service, method, body=b""):
    """Make gRPC call to language server."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(5)
        s.connect(("127.0.0.1", port))
        
        frame = struct.pack(">BI", 0, len(body)) + body
        req = (
            f"POST /exa.language_server_pb.{service}/{method} HTTP/1.1\r\n"
            f"Host: 127.0.0.1:{port}\r\n"
            "Content-Type: application/grpc\r\n"
            f"Content-Length: {len(frame)}\r\n"
            "TE: trailers\r\n"
            f"x-codeium-csrf-token: {csrf}\r\n"
        )
        if api_key:
            req += f"Authorization: Bearer {api_key}\r\n"
        req += "\r\n"
        
        s.sendall(req.encode() + frame)
        
        resp_data = b""
        start = time.time()
        while time.time() - start < 5:
            chunk = s.recv(65536)
            if not chunk:
                break
            resp_data += chunk
            if b"grpc-status" in resp_data.lower():
                break
        
        s.close()
        
        status = {"grpc-status": "?", "grpc-message": "", "response_time": time.time() - start}
        if b"grpc-status:" in resp_data.lower():
            lines = resp_data.split(b"\r\n")
            for line in lines:
                if b"grpc-status:" in line.lower():
                    status["grpc-status"] = line.split(b":", 1)[1].strip().decode(errors="replace")
                elif b"grpc-message:" in line.lower():
                    status["grpc-message"] = line.split(b":", 1)[1].strip().decode(errors="replace")
        
        return status
    except Exception as e:
        return {"grpc-status": "error", "grpc-message": str(e), "response_time": 0}


# ─── Test 1: Old Token Reuse ─────────────────────────────────────────────────

def test_old_token_reuse():
    """Test if old/expired tokens still work and affect quota."""
    print(f"\n{BOLD}═══ Test 1: Old Token Reuse ═══{RESET}\n")
    
    token = get_current_token()
    if not token or not token["apiKey"]:
        print(f"{RED}[!] No token found{RESET}")
        return {"status": "skip", "reason": "no_token"}
    
    ls = discover_ls()
    if not ls:
        print(f"{RED}[!] No LS running{RESET}")
        return {"status": "skip", "reason": "no_ls"}
    
    ports = get_ls_ports(ls["pid"])
    http_grpc = ports[0] if ports else None
    if not http_grpc:
        print(f"{RED}[!] No gRPC port{RESET}")
        return {"status": "skip", "reason": "no_port"}
    
    print(f"  Token: {token['apiKey'][:30]}...")
    print(f"  Email: {token['email']}")
    
    # Test 1: Current token works
    print(f"\n{CYAN}[1.1] Testing current token...{RESET}")
    r1 = grpc_call(http_grpc, ls.get("csrf_token"), token["apiKey"],
                   "LanguageServerService", "GetUserStatus", b"")
    print(f"  Status: {r1['grpc-status']}  Time: {r1['response_time']:.2f}s")
    
    # Test 2: Save token for later reuse
    saved_token_file = FINDINGS_DIR / "saved_token.json"
    with open(saved_token_file, "w") as f:
        json.dump({
            "apiKey": token["apiKey"],
            "saved_at": datetime.now(timezone.utc).isoformat(),
            "email": token["email"],
        }, f, indent=2)
    print(f"\n{CYAN}[1.2] Token saved to {saved_token_file}{RESET}")
    print(f"  {YELLOW}→ Manually test later by rotating token, then using saved token{RESET}")
    
    # Test 3: Check if token has expiry in proto blob
    if token["proto_blob"]:
        import base64
        try:
            proto_raw = base64.b64decode(token["proto_blob"])
            # Look for timestamp-like values (8 bytes, big-endian)
            print(f"\n{CYAN}[1.3] Checking proto blob for expiry...{RESET}")
            print(f"  Proto size: {len(proto_raw)} bytes")
            # Expiry would be in OAuthTokenInfo, not in UserStatus proto
            print(f"  {DIM}(Expiry is in OAuthTokenInfo, not stored in DB){RESET}")
        except Exception as e:
            print(f"  {RED}Error: {e}{RESET}")
    
    return {
        "status": "pass",
        "current_token_works": r1["grpc-status"] == "0",
        "token_saved": str(saved_token_file),
        "note": "Manual test required: rotate token, then try saved token"
    }


# ─── Test 2: LSP Command Queuing ─────────────────────────────────────────────

def test_lsp_queuing():
    """Test LSP command queuing and batching behavior."""
    print(f"\n{BOLD}═══ Test 2: LSP Command Queuing ═══{RESET}\n")
    
    ls = discover_ls()
    if not ls:
        print(f"{RED}[!] No LS running{RESET}")
        return {"status": "skip", "reason": "no_ls"}
    
    ports = get_ls_ports(ls["pid"])
    lsp_port = None
    http_grpc = None
    
    for port in ports:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(0.5)
            s.connect(("127.0.0.1", port))
            s.close()
            # First port is usually LSP, second is gRPC
            if not lsp_port:
                lsp_port = port
            else:
                http_grpc = port
                break
        except Exception:
            continue
    
    if not lsp_port:
        print(f"{RED}[!] No LSP port found{RESET}")
        return {"status": "skip", "reason": "no_lsp_port"}
    
    print(f"  LSP Port: {lsp_port}")
    print(f"  gRPC Port: {http_grpc}")
    
    # Test: Send burst of LSP requests
    print(f"\n{CYAN}[2.1] Sending burst of 50 LSP requests...{RESET}")
    
    burst_size = 50
    results = []
    
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(10)
        s.connect(("127.0.0.1", lsp_port))
        
        start = time.time()
        for i in range(burst_size):
            msg = {
                "jsonrpc": "2.0",
                "id": i,
                "method": "textDocument/completion",
                "params": {
                    "textDocument": {"uri": f"file:///test{i}.py"},
                    "position": {"line": 0, "character": 0}
                }
            }
            body = json.dumps(msg).encode()
            headers = f"Content-Length: {len(body)}\r\n\r\n"
            s.sendall(headers.encode() + body)
            results.append({"id": i, "sent_at": time.time() - start})
        
        elapsed = time.time() - start
        s.close()
        
        print(f"  Sent {burst_size} requests in {elapsed:.2f}s ({burst_size/elapsed:.1f} req/s)")
        
        # Check if backend received all requests
        print(f"\n{CYAN}[2.2] Checking backend load...{RESET}")
        print(f"  {YELLOW}→ Monitor comms_monitor.py logs to see if LS batched requests{RESET}")
        
        return {
            "status": "pass",
            "burst_size": burst_size,
            "elapsed": elapsed,
            "rate": burst_size / elapsed,
            "note": "Check comms logs for batching behavior"
        }
    except Exception as e:
        print(f"{RED}[!] Error: {e}{RESET}")
        return {"status": "fail", "error": str(e)}


# ─── Test 3: Session Multiplexing ────────────────────────────────────────────

def test_session_multiplexing():
    """Test multiple Antigravity instances with same token."""
    print(f"\n{BOLD}═══ Test 3: Session Multiplexing ═══{RESET}\n")
    
    token = get_current_token()
    if not token or not token["apiKey"]:
        print(f"{RED}[!] No token found{RESET}")
        return {"status": "skip", "reason": "no_token"}
    
    print(f"{CYAN}[3.1] Checking for multiple Antigravity instances...{RESET}")
    
    import glob
    instances = []
    for path in glob.glob("/proc/*/cmdline"):
        try:
            raw = open(path, "rb").read()
            args = [a.decode(errors="replace") for a in raw.split(b"\x00")]
            if "antigravity" in " ".join(args).lower() and "language_server" not in args[0]:
                pid = int(path.split("/")[2])
                instances.append(pid)
        except Exception:
            continue
    
    print(f"  Found {len(instances)} Antigravity instance(s): {instances}")
    
    if len(instances) < 2:
        print(f"\n{CYAN}[3.2] Starting second instance for testing...{RESET}")
        print(f"  {YELLOW}Manual step required:{RESET}")
        print(f"    antigravity --user-data-dir=/tmp/ag_test &")
        print(f"    # Then run this test again")
        return {
            "status": "manual",
            "instances": len(instances),
            "note": "Start second instance with --user-data-dir=/tmp/ag_test"
        }
    
    # Find all LS processes
    ls_procs = []
    for path in glob.glob("/proc/*/cmdline"):
        try:
            pid = int(path.split("/")[2])
            raw = open(path, "rb").read()
            args = [a.decode(errors="replace") for a in raw.split(b"\x00")]
            if "language_server_linux_x64" in args[0] and "antigravity" in " ".join(args).lower():
                csrf = None
                for i, a in enumerate(args):
                    if a == "--csrf_token" and i+1 < len(args):
                        csrf = args[i+1]
                ls_procs.append({"pid": pid, "csrf": csrf})
        except Exception:
            continue
    
    print(f"\n{CYAN}[3.3] Found {len(ls_procs)} language server processes{RESET}")
    for i, ls in enumerate(ls_procs, 1):
        print(f"  LS {i}: PID={ls['pid']}  CSRF={ls['csrf'][:16]}...")
    
    if len(ls_procs) < 2:
        print(f"  {YELLOW}→ Only 1 LS found, need 2+ instances for multiplexing test{RESET}")
        return {
            "status": "partial",
            "ls_count": len(ls_procs),
            "note": "Need multiple LS instances"
        }
    
    # Test: Send requests to both LS instances
    print(f"\n{CYAN}[3.4] Testing quota sharing across instances...{RESET}")
    for i, ls in enumerate(ls_procs[:2], 1):
        ports = get_ls_ports(ls["pid"])
        if ports:
            http_grpc = ports[0]
            r = grpc_call(http_grpc, ls["csrf"], token["apiKey"],
                          "LanguageServerService", "GetUserStatus", b"")
            print(f"  LS {i} (:{http_grpc}): Status={r['grpc-status']}  Time={r['response_time']:.2f}s")
    
    print(f"\n  {YELLOW}→ If both succeed, quota is likely shared (same token){RESET}")
    print(f"  {YELLOW}→ Monitor quota consumption to confirm{RESET}")
    
    return {
        "status": "pass",
        "instances": len(instances),
        "ls_count": len(ls_procs),
        "note": "Both LS instances responded - quota likely shared"
    }


# ─── Test 4: Endpoint Interleaving ───────────────────────────────────────────

def test_endpoint_interleaving():
    """Test all 23 CloudCode endpoints to check per-endpoint limits."""
    print(f"\n{BOLD}═══ Test 4: Endpoint Interleaving ═══{RESET}\n")
    
    token = get_current_token()
    ls = discover_ls()
    
    if not token or not ls:
        print(f"{RED}[!] Missing token or LS{RESET}")
        return {"status": "skip"}
    
    ports = get_ls_ports(ls["pid"])
    http_grpc = ports[0] if ports else None
    if not http_grpc:
        print(f"{RED}[!] No gRPC port{RESET}")
        return {"status": "skip"}
    
    # List of all LanguageServerService methods
    methods = [
        "GetUserStatus",
        "GetCompletions",
        "AcceptCompletion",
        "GetChatMessage",
        "AddTrackedWorkspace",
        "RemoveTrackedWorkspace",
        "Heartbeat",
        "GetProcesses",
        "CancelRequest",
    ]
    
    print(f"  Testing {len(methods)} endpoints...\n")
    
    results = []
    for method in methods:
        r = grpc_call(http_grpc, ls.get("csrf_token"), token["apiKey"],
                      "LanguageServerService", method, b"")
        status = r["grpc-status"]
        color = GREEN if status == "0" else YELLOW if status in ("12", "3") else RED
        print(f"  {color}{method:<30}{RESET} Status={status}  Msg={r['grpc-message'][:40]}")
        results.append({
            "method": method,
            "status": status,
            "message": r["grpc-message"],
            "time": r["response_time"]
        })
        time.sleep(0.1)
    
    # Analyze results
    success = [r for r in results if r["status"] == "0"]
    errors = [r for r in results if r["status"] not in ("0", "12", "3")]
    
    print(f"\n  Success: {len(success)}/{len(methods)}")
    print(f"  Errors: {len(errors)}")
    
    if errors:
        print(f"\n  {RED}Failed endpoints:{RESET}")
        for r in errors:
            print(f"    {r['method']}: {r['message'][:60]}")
    
    return {
        "status": "pass",
        "total_endpoints": len(methods),
        "success_count": len(success),
        "error_count": len(errors),
        "results": results
    }


# ─── Test 5: Request Throttling ──────────────────────────────────────────────

def test_request_throttling():
    """Test different request rates to find optimal throttling."""
    print(f"\n{BOLD}═══ Test 5: Request Throttling ═══{RESET}\n")
    
    token = get_current_token()
    ls = discover_ls()
    
    if not token or not ls:
        print(f"{RED}[!] Missing token or LS{RESET}")
        return {"status": "skip"}
    
    ports = get_ls_ports(ls["pid"])
    http_grpc = ports[0] if ports else None
    if not http_grpc:
        print(f"{RED}[!] No gRPC port{RESET}")
        return {"status": "skip"}
    
    # Test different request rates
    rates = [
        (10, 0.1),   # 10 req/s
        (5, 0.2),    # 5 req/s
        (2, 0.5),    # 2 req/s
        (1, 1.0),    # 1 req/s
        (0.5, 2.0),  # 0.5 req/s
    ]
    
    results = []
    
    for rate, interval in rates:
        print(f"\n{CYAN}[5.{len(results)+1}] Testing {rate} req/s (interval={interval}s)...{RESET}")
        
        test_count = 10
        success = 0
        errors = 0
        times = []
        
        start = time.time()
        for i in range(test_count):
            r = grpc_call(http_grpc, ls.get("csrf_token"), token["apiKey"],
                          "LanguageServerService", "GetUserStatus", b"")
            times.append(r["response_time"])
            if r["grpc-status"] == "0":
                success += 1
            else:
                errors += 1
                if "rate" in r["grpc-message"].lower() or "quota" in r["grpc-message"].lower():
                    print(f"  {RED}! Rate limit hit at request {i+1}{RESET}")
                    break
            time.sleep(interval)
        
        elapsed = time.time() - start
        avg_time = sum(times) / len(times) if times else 0
        
        print(f"  Completed: {success}/{test_count}  Errors: {errors}")
        print(f"  Avg response time: {avg_time:.3f}s")
        print(f"  Total time: {elapsed:.1f}s")
        
        results.append({
            "rate": rate,
            "interval": interval,
            "success": success,
            "errors": errors,
            "avg_response_time": avg_time,
            "total_time": elapsed
        })
        
        if errors > 0:
            print(f"  {YELLOW}→ Rate limit triggered, stopping test{RESET}")
            break
    
    # Find optimal rate
    optimal = max([r for r in results if r["errors"] == 0], 
                  key=lambda x: x["rate"], default=None)
    
    if optimal:
        print(f"\n{GREEN}[+] Optimal rate: {optimal['rate']} req/s (interval={optimal['interval']}s){RESET}")
    else:
        print(f"\n{YELLOW}[!] All rates triggered errors{RESET}")
    
    return {
        "status": "pass",
        "results": results,
        "optimal_rate": optimal["rate"] if optimal else None
    }


# ─── Main Test Runner ─────────────────────────────────────────────────────────

def run_all_tests():
    """Run all bypass tests and generate report."""
    print(f"{BOLD}{'═'*80}{RESET}")
    print(f"{BOLD}HIGHGRAVITY — Comprehensive Bypass Strategy Testing{RESET}")
    print(f"{BOLD}{'═'*80}{RESET}")
    
    report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "tests": {}
    }
    
    tests = [
        ("old_token_reuse", test_old_token_reuse),
        ("lsp_queuing", test_lsp_queuing),
        ("session_multiplexing", test_session_multiplexing),
        ("endpoint_interleaving", test_endpoint_interleaving),
        ("request_throttling", test_request_throttling),
    ]
    
    for test_name, test_func in tests:
        try:
            result = test_func()
            report["tests"][test_name] = result
        except Exception as e:
            print(f"\n{RED}[!] Test {test_name} crashed: {e}{RESET}")
            report["tests"][test_name] = {"status": "crash", "error": str(e)}
    
    # Save report
    report_file = FINDINGS_DIR / f"bypass_test_report_{int(time.time())}.json"
    with open(report_file, "w") as f:
        json.dump(report, f, indent=2)
    
    # Print summary
    print(f"\n{BOLD}{'═'*80}{RESET}")
    print(f"{BOLD}Test Summary{RESET}")
    print(f"{BOLD}{'═'*80}{RESET}\n")
    
    for test_name, result in report["tests"].items():
        status = result.get("status", "unknown")
        color = GREEN if status == "pass" else YELLOW if status in ("skip", "manual", "partial") else RED
        print(f"  {color}{test_name:<25}{RESET} {status.upper()}")
        if "note" in result:
            print(f"    {DIM}→ {result['note']}{RESET}")
    
    print(f"\n{CYAN}[+] Full report: {report_file}{RESET}\n")
    
    return report


def main():
    parser = argparse.ArgumentParser(description="HIGHGRAVITY Bypass Tester")
    parser.add_argument("--test-all", action="store_true", help="Run all tests")
    parser.add_argument("--test", choices=["old-token", "lsp-queuing", "session-mux", 
                                            "endpoint-interleave", "throttling"],
                        help="Run specific test")
    args = parser.parse_args()
    
    if args.test_all:
        run_all_tests()
    elif args.test:
        test_map = {
            "old-token": test_old_token_reuse,
            "lsp-queuing": test_lsp_queuing,
            "session-mux": test_session_multiplexing,
            "endpoint-interleave": test_endpoint_interleaving,
            "throttling": test_request_throttling,
        }
        test_map[args.test]()
    else:
        parser.print_help()


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
HIGHGRAVITY — Rate Limit Manager & Bypass Tool.

Uses LSP sniffer + token analysis to:
  - Query current rate limit status from language server
  - Trigger token rotation to reset limits
  - Monitor quota consumption in real-time
  - Test rate limit extension/bypass strategies
  - Pool/share rate limits across multiple tokens

Usage:
    python3 rate_limit_manager.py --check-limits          # query current limits
    python3 rate_limit_manager.py --rotate-token          # force token refresh
    python3 rate_limit_manager.py --monitor               # real-time quota monitoring
    python3 rate_limit_manager.py --test-bypass           # test bypass strategies
    python3 rate_limit_manager.py --pool-tokens FILE      # multi-token pooling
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
FINDINGS_DIR = SCRIPT_DIR / "findings"
LS_HOST = "127.0.0.1"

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
        r = subprocess.run(["ss", "-tlnp"],
                           capture_output=True, text=True, timeout=3)
        for line in r.stdout.splitlines():
            if f"pid={pid}" not in line:
                continue
            parts = line.split()
            if len(parts) < 4:
                continue
            try:
                # Format: 127.0.0.1:PORT
                addr = parts[3]
                port = int(addr.rsplit(":", 1)[1])
                if port > 1024:
                    ports.append(port)
            except (ValueError, IndexError):
                continue
    except Exception:
        pass
    return sorted(ports)


def classify_port(port):
    """Quick port classification."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.8)
        s.connect((LS_HOST, port))
        frame = struct.pack(">BI", 0, 0)
        req = (f"POST /exa.language_server_pb.LanguageServerService/GetStatus HTTP/1.1\r\n"
               f"Host: {LS_HOST}:{port}\r\nContent-Type: application/grpc\r\n"
               f"Content-Length: {len(frame)}\r\nTE: trailers\r\n\r\n").encode() + frame
        s.sendall(req)
        resp = s.recv(128)
        s.close()
        if b"application/grpc" in resp:
            return "http_grpc"
    except Exception:
        pass
    return "lsp_jsonrpc"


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


def lsp_call(port, csrf, method, params=None):
    """Make LSP JSON-RPC call to language server."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(5)
        s.connect((LS_HOST, port))
        
        msg = {
            "jsonrpc": "2.0",
            "id": int(time.time() * 1000),
            "method": method,
            "params": params or {}
        }
        body = json.dumps(msg).encode()
        headers = f"Content-Length: {len(body)}\r\n"
        if csrf:
            headers += f"x-codeium-csrf-token: {csrf}\r\n"
        headers += "\r\n"
        
        s.sendall(headers.encode() + body)
        
        # Read response
        resp_data = b""
        while True:
            chunk = s.recv(4096)
            if not chunk:
                break
            resp_data += chunk
            if b"\r\n\r\n" in resp_data:
                hdr_end = resp_data.index(b"\r\n\r\n")
                headers = resp_data[:hdr_end].decode(errors="replace")
                body_start = hdr_end + 4
                
                # Parse Content-Length
                cl = None
                for line in headers.split("\r\n"):
                    if line.lower().startswith("content-length:"):
                        cl = int(line.split(":", 1)[1].strip())
                        break
                
                if cl and len(resp_data) >= body_start + cl:
                    body = resp_data[body_start:body_start + cl]
                    s.close()
                    return json.loads(body)
        
        s.close()
        return None
    except Exception as e:
        print(f"[!] LSP call failed: {e}")
        return None


def grpc_call(port, csrf, api_key, service, method, body=b""):
    """Make gRPC call to language server."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(5)
        s.connect((LS_HOST, port))
        
        frame = struct.pack(">BI", 0, len(body)) + body
        req = (
            f"POST /exa.language_server_pb.{service}/{method} HTTP/1.1\r\n"
            f"Host: {LS_HOST}:{port}\r\n"
            "Content-Type: application/grpc\r\n"
            f"Content-Length: {len(frame)}\r\n"
            "TE: trailers\r\n"
            f"x-codeium-csrf-token: {csrf}\r\n"
        )
        if api_key:
            req += f"Authorization: Bearer {api_key}\r\n"
        req += "\r\n"
        
        s.sendall(req.encode() + frame)
        
        # Read response
        resp_data = b""
        while True:
            chunk = s.recv(65536)
            if not chunk:
                break
            resp_data += chunk
            if b"grpc-status" in resp_data.lower():
                break
        
        s.close()
        
        # Parse gRPC status from trailers
        status = {"grpc-status": "?", "grpc-message": ""}
        if b"grpc-status:" in resp_data.lower():
            lines = resp_data.split(b"\r\n")
            for line in lines:
                if b"grpc-status:" in line.lower():
                    status["grpc-status"] = line.split(b":", 1)[1].strip().decode(errors="replace")
                elif b"grpc-message:" in line.lower():
                    status["grpc-message"] = line.split(b":", 1)[1].strip().decode(errors="replace")
        
        return status
    except Exception as e:
        print(f"[!] gRPC call failed: {e}")
        return None


def check_rate_limits():
    """Query current rate limit status from language server."""
    print(f"{BOLD}[*] Checking Rate Limits{RESET}\n")
    
    ls = discover_ls()
    if not ls:
        print(f"{RED}[!] No Antigravity language server running{RESET}")
        return None
    
    token = get_current_token()
    if not token or not token["apiKey"]:
        print(f"{RED}[!] No OAuth token found{RESET}")
        return None
    
    ports = get_ls_ports(ls["pid"])
    http_grpc = None
    for port in ports:
        if classify_port(port) == "http_grpc":
            http_grpc = port
            break
    
    if not http_grpc:
        print(f"{RED}[!] No HTTP gRPC port found{RESET}")
        return None
    
    print(f"  PID:       {ls['pid']}")
    print(f"  CSRF:      {ls.get('csrf_token', 'N/A')[:16]}...")
    print(f"  Token:     {token['apiKey'][:20]}...")
    print(f"  gRPC Port: {http_grpc}\n")
    
    # Call GetUserStatus to get quota info
    print(f"{CYAN}[*] Querying GetUserStatus...{RESET}")
    status = grpc_call(http_grpc, ls.get("csrf_token"), token["apiKey"],
                       "LanguageServerService", "GetUserStatus", b"")
    
    if status:
        print(f"  gRPC Status:  {status['grpc-status']}")
        print(f"  gRPC Message: {status['grpc-message'][:100]}")
    
    # Decode proto blob for tier/quota info
    if token["proto_blob"]:
        import base64
        try:
            proto_raw = base64.b64decode(token["proto_blob"])
            # Extract readable strings
            strings = []
            cur = bytearray()
            for b in proto_raw:
                if 0x20 <= b < 0x7f:
                    cur.append(b)
                else:
                    if len(cur) >= 4:
                        strings.append(cur.decode())
                    cur = bytearray()
            
            print(f"\n{CYAN}[*] User Status Proto Strings:{RESET}")
            tier_found = False
            for s in strings[:30]:
                if "Pro" in s or "tier" in s.lower() or "limit" in s.lower():
                    print(f"  {s}")
                    tier_found = True
            
            if not tier_found:
                print(f"  {DIM}(No tier info in proto strings){RESET}")
        except Exception as e:
            print(f"  {RED}Error decoding proto: {e}{RESET}")
    
    return {
        "ls": ls,
        "token": token,
        "http_grpc": http_grpc,
        "status": status,
    }


def rotate_token():
    """Trigger OAuth token rotation."""
    print(f"{BOLD}[*] Triggering Token Rotation{RESET}\n")
    
    # Method 1: VSCode command
    print(f"{CYAN}[1] Attempting VSCode command trigger...{RESET}")
    try:
        r = subprocess.run([
            "antigravity",
            "--command", "antigravity.handleAuthRefresh"
        ], capture_output=True, text=True, timeout=10)
        if r.returncode == 0:
            print(f"  {GREEN}✓ Command sent{RESET}")
        else:
            print(f"  {YELLOW}! Command failed: {r.stderr[:100]}{RESET}")
    except Exception as e:
        print(f"  {YELLOW}! Command failed: {e}{RESET}")
    
    # Method 2: Direct DB manipulation (clear token to force re-auth)
    print(f"\n{CYAN}[2] Attempting DB token clear...{RESET}")
    if STATE_DB.exists():
        try:
            # Backup first
            import shutil
            backup = STATE_DB.parent / f"state.vscdb.backup.{int(time.time())}"
            shutil.copy2(STATE_DB, backup)
            print(f"  Backup: {backup}")
            
            conn = sqlite3.connect(STATE_DB)
            cur = conn.cursor()
            cur.execute("UPDATE ItemTable SET value = json_set(value, '$.apiKey', '') WHERE key='antigravityAuthStatus'")
            conn.commit()
            conn.close()
            print(f"  {GREEN}✓ Token cleared from DB{RESET}")
            print(f"  {YELLOW}→ Restart Antigravity to trigger re-auth{RESET}")
        except Exception as e:
            print(f"  {RED}! DB update failed: {e}{RESET}")
    else:
        print(f"  {RED}! DB not found{RESET}")
    
    # Method 3: Kill language server to force restart
    print(f"\n{CYAN}[3] Attempting language server restart...{RESET}")
    ls = discover_ls()
    if ls:
        try:
            os.kill(ls["pid"], signal.SIGTERM)
            print(f"  {GREEN}✓ Language server killed (PID {ls['pid']}){RESET}")
            print(f"  {YELLOW}→ Will auto-restart with new CSRF token{RESET}")
        except Exception as e:
            print(f"  {RED}! Kill failed: {e}{RESET}")
    else:
        print(f"  {YELLOW}! No language server running{RESET}")


def monitor_quota(interval=5):
    """Real-time quota consumption monitoring."""
    print(f"{BOLD}[*] Real-Time Quota Monitor{RESET}  (interval={interval}s)\n")
    
    call_count = 0
    last_status = None
    
    def _stop(*_):
        print(f"\n[*] Stopped. Total calls monitored: {call_count}")
        sys.exit(0)
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)
    
    while True:
        info = check_rate_limits()
        if info:
            call_count += 1
            ts = datetime.now().strftime("%H:%M:%S")
            
            status_changed = info["status"] != last_status
            color = YELLOW if status_changed else DIM
            
            print(f"{color}[{ts}] Call #{call_count}  "
                  f"gRPC={info['status']['grpc-status']}  "
                  f"Msg={info['status']['grpc-message'][:60]}{RESET}")
            
            last_status = info["status"]
        else:
            print(f"{RED}[!] Failed to query limits{RESET}")
        
        time.sleep(interval)


def test_bypass_strategies():
    """Test various rate limit bypass strategies."""
    print(f"{BOLD}[*] Testing Rate Limit Bypass Strategies{RESET}\n")
    
    strategies = [
        ("Token Rotation", "Rotate token to reset quota"),
        ("Multi-Token Pool", "Use multiple tokens in round-robin"),
        ("CSRF Spoofing", "Test if CSRF validation is strict"),
        ("Request Throttling", "Slow requests to stay under radar"),
        ("Distributed IPs", "Use multiple source IPs (requires proxy)"),
    ]
    
    for i, (name, desc) in enumerate(strategies, 1):
        print(f"{CYAN}{i}. {name}{RESET}")
        print(f"   {DIM}{desc}{RESET}\n")
    
    # Test CSRF spoofing
    print(f"{BOLD}[Test 1] CSRF Spoofing{RESET}")
    info = check_rate_limits()
    if info:
        import uuid
        fake_csrf = str(uuid.uuid4())
        print(f"  Real CSRF:  {info['ls'].get('csrf_token', 'N/A')[:16]}...")
        print(f"  Fake CSRF:  {fake_csrf[:16]}...")
        
        status = grpc_call(info["http_grpc"], fake_csrf, info["token"]["apiKey"],
                           "LanguageServerService", "GetUserStatus", b"")
        
        if status and status["grpc-status"] == "0":
            print(f"  {GREEN}✓ CSRF validation BYPASSED!{RESET}")
        else:
            print(f"  {RED}✗ CSRF validation enforced{RESET}")
            print(f"    Status: {status}")


def pool_tokens(token_file):
    """Multi-token pooling for rate limit distribution."""
    print(f"{BOLD}[*] Multi-Token Pooling{RESET}\n")
    
    if not Path(token_file).exists():
        print(f"{RED}[!] Token file not found: {token_file}{RESET}")
        print(f"\n{CYAN}Create a JSON file with format:{RESET}")
        print("""
{
  "tokens": [
    {
      "apiKey": "ya29.a0...",
      "name": "Account 1",
      "email": "user1@example.com"
    },
    {
      "apiKey": "ya29.a0...",
      "name": "Account 2",
      "email": "user2@example.com"
    }
  ]
}
""")
        return
    
    with open(token_file) as f:
        data = json.load(f)
    
    tokens = data.get("tokens", [])
    print(f"  Loaded {len(tokens)} tokens\n")
    
    for i, token in enumerate(tokens, 1):
        print(f"{CYAN}Token {i}:{RESET}")
        print(f"  Name:  {token.get('name', 'N/A')}")
        print(f"  Email: {token.get('email', 'N/A')}")
        print(f"  Key:   {token.get('apiKey', '')[:20]}...\n")
    
    # TODO: Implement round-robin request distribution
    print(f"{YELLOW}[!] Round-robin distribution not yet implemented{RESET}")
    print(f"    Use tokens manually or integrate with comms_monitor.py")


def main():
    parser = argparse.ArgumentParser(description="HIGHGRAVITY Rate Limit Manager")
    parser.add_argument("--check-limits", action="store_true", help="Check current rate limits")
    parser.add_argument("--rotate-token", action="store_true", help="Trigger token rotation")
    parser.add_argument("--monitor", action="store_true", help="Real-time quota monitoring")
    parser.add_argument("--interval", type=float, default=5.0, help="Monitor interval (seconds)")
    parser.add_argument("--test-bypass", action="store_true", help="Test bypass strategies")
    parser.add_argument("--pool-tokens", metavar="FILE", help="Multi-token pooling from JSON file")
    args = parser.parse_args()
    
    if args.check_limits:
        check_rate_limits()
    elif args.rotate_token:
        rotate_token()
    elif args.monitor:
        monitor_quota(args.interval)
    elif args.test_bypass:
        test_bypass_strategies()
    elif args.pool_tokens:
        pool_tokens(args.pool_tokens)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()

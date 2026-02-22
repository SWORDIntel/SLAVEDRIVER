#!/usr/bin/env python3
"""
HIGHGRAVITY — Antigravity Agent LSP Server Sniffer & Client.

Connects to the Antigravity language server (Go binary, JSON-RPC 2.0)
on localhost and sniffs/interacts with all LSP traffic.

Ports (dynamic — discovered from process cmdline each run):
  LSP JSON-RPC  — language server main (JSON-RPC over TCP)
  HTTP gRPC     — plain HTTP gRPC endpoint
  HTTPS gRPC    — TLS gRPC endpoint
  Extension srv — Antigravity main process (CSRF-protected)

  All ports and CSRF token are read live from /proc/<pid>/cmdline
  so this tool works correctly after every Antigravity restart.

Usage:
    python3 lsp_sniffer.py --probe              # Probe all ports, dump capabilities
    python3 lsp_sniffer.py --sniff              # Transparent proxy sniffer
    python3 lsp_sniffer.py --monitor            # Live monitor of LSP traffic
    python3 lsp_sniffer.py --agent-status       # Query agent/model state
    python3 lsp_sniffer.py --send METHOD [JSON] # Send raw JSON-RPC method
    python3 lsp_sniffer.py --complete FILE L C  # Trigger completion probe
"""

import argparse
import json
import os
import signal
import socket
import sqlite3
import ssl
import sys
import threading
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

LS_HOST = "127.0.0.1"
ANTIGRAVITY_LS_BIN = "antigravity/bin/language_server_linux_x64"


def discover_ls_process():
    """Read /proc/<pid>/cmdline for all language_server_linux_x64 processes
    belonging to Antigravity (not windsurf/codeium) and return parsed config."""
    import glob
    results = []
    for cmdline_path in glob.glob("/proc/*/cmdline"):
        try:
            with open(cmdline_path, "rb") as f:
                raw = f.read()
            args = raw.split(b"\x00")
            cmd = args[0].decode(errors="replace")
            if "language_server_linux_x64" not in cmd:
                continue
            # Skip non-antigravity instances (windsurf, codeium standalone)
            args_str = [a.decode(errors="replace") for a in args]
            full = " ".join(args_str)
            if "windsurf" in full.lower() and "antigravity" not in full.lower():
                continue
            if "antigravity" not in full.lower() and "daily-cloudcode" not in full.lower():
                continue
            cfg = {"pid": int(cmdline_path.split("/")[2]), "cmd": full}
            # Parse key flags
            for i, a in enumerate(args_str):
                if a == "--csrf_token" and i + 1 < len(args_str):
                    cfg["csrf_token"] = args_str[i + 1]
                elif a == "--extension_server_port" and i + 1 < len(args_str):
                    cfg["extension_server_port"] = int(args_str[i + 1])
                elif a == "--cloud_code_endpoint" and i + 1 < len(args_str):
                    cfg["cloud_code_endpoint"] = args_str[i + 1]
                elif a == "--workspace_id" and i + 1 < len(args_str):
                    cfg["workspace_id"] = args_str[i + 1]
            results.append(cfg)
        except Exception:
            continue
    return results


def discover_ls_ports(pid):
    """Find listening ports owned by a specific PID using ss."""
    import subprocess
    ports = []
    try:
        r = subprocess.run(
            ["ss", "-tlnp", f"pid={pid}"],
            capture_output=True, text=True, timeout=3
        )
        for line in r.stdout.splitlines():
            # Line format: LISTEN 0 N 127.0.0.1:PORT  0.0.0.0:*  users:(("name",pid=N,fd=N))
            if f"pid={pid}" not in line:
                continue
            parts = line.split()
            if len(parts) < 4:
                continue
            local = parts[3]  # e.g. 127.0.0.1:41215 or *:39593
            try:
                port = int(local.rsplit(":", 1)[1])
                if port > 1024:
                    ports.append(port)
            except (ValueError, IndexError):
                continue
    except Exception:
        pass
    # Fallback: parse /proc/<pid>/fd symlinks to find socket inodes,
    # then match against /proc/net/tcp
    if not ports:
        try:
            import os
            import glob as _glob
            # Get socket inodes for this PID
            inodes = set()
            for fd_link in _glob.glob(f"/proc/{pid}/fd/*"):
                try:
                    target = os.readlink(fd_link)
                    if target.startswith("socket:["):
                        inodes.add(target[8:-1])  # extract inode number
                except Exception:
                    continue
            # Scan /proc/net/tcp and tcp6
            for tcp_file in ["/proc/net/tcp", "/proc/net/tcp6"]:
                try:
                    with open(tcp_file) as f:
                        for line in f.readlines()[1:]:
                            parts = line.split()
                            if len(parts) < 10:
                                continue
                            if parts[3] != "0A":  # LISTEN
                                continue
                            inode = parts[9]
                            if inode not in inodes:
                                continue
                            port_hex = parts[1].rsplit(":", 1)[1]
                            port = int(port_hex, 16)
                            if port > 1024:
                                ports.append(port)
                except Exception:
                    continue
        except Exception:
            pass
    return list(set(ports))


def classify_ports(ports, extension_server_port=None):
    """Probe each port to classify as LSP JSON-RPC, HTTP gRPC, or HTTPS gRPC."""
    classified = {}
    for port in ports:
        if extension_server_port and port == extension_server_port:
            classified[port] = "extension_server"
            continue
        # Try plain HTTP gRPC probe
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(1)
            s.connect((LS_HOST, port))
            import struct
            frame = struct.pack(">BI", 0, 0)
            req = (f"POST /exa.language_server_pb.LanguageServerService/GetStatus HTTP/1.1\r\n"
                   f"Host: {LS_HOST}:{port}\r\nContent-Type: application/grpc\r\n"
                   f"Content-Length: {len(frame)}\r\nTE: trailers\r\n\r\n").encode() + frame
            s.sendall(req)
            resp = s.recv(256)
            s.close()
            if b"application/grpc" in resp:
                classified[port] = "http_grpc"
                continue
            elif b"HTTPS server" in resp or b"400 Bad Request" in resp:
                classified[port] = "https_grpc"
                continue
        except Exception:
            pass
        # Try TLS
        try:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            raw = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            raw.settimeout(1)
            raw.connect((LS_HOST, port))
            s = ctx.wrap_socket(raw, server_hostname=LS_HOST)
            import struct
            frame = struct.pack(">BI", 0, 0)
            req = (f"POST /exa.language_server_pb.LanguageServerService/GetStatus HTTP/1.1\r\n"
                   f"Host: {LS_HOST}:{port}\r\nContent-Type: application/grpc\r\n"
                   f"Content-Length: {len(frame)}\r\nTE: trailers\r\n\r\n").encode() + frame
            s.sendall(req)
            resp = s.recv(256)
            s.close()
            if b"application/grpc" in resp:
                classified[port] = "https_grpc"
                continue
        except Exception:
            pass
        # Try LSP JSON-RPC (needs longer timeout — LS may be slow to respond)
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(3)
            s.connect((LS_HOST, port))
            msg = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                   "params": {"processId": os.getpid(), "clientInfo": {"name": "probe"},
                               "rootUri": None, "capabilities": {}}}
            body = json.dumps(msg).encode()
            s.sendall(f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
            resp = b""
            try:
                while len(resp) < 2048:
                    chunk = s.recv(1024)
                    if not chunk:
                        break
                    resp += chunk
                    if b"Content-Length" in resp:
                        break
            except Exception:
                pass
            s.close()
            if b"Content-Length" in resp:
                classified[port] = "lsp_jsonrpc"
                continue
        except Exception:
            pass
        classified[port] = "unknown"
    return classified


def get_live_config():
    """Return (csrf_token, ports_dict) for the running Antigravity LS."""
    procs = discover_ls_process()
    if not procs:
        return None, {}
    # Pick most recently started (highest PID)
    proc = sorted(procs, key=lambda p: p["pid"])[-1]
    csrf = proc.get("csrf_token", "")
    ext_port = proc.get("extension_server_port")
    pid = proc["pid"]
    raw_ports = discover_ls_ports(pid)
    classified = classify_ports(raw_ports, ext_port)
    ports = {
        "pid": pid,
        "csrf_token": csrf,
        "extension_server_port": ext_port,
        "cloud_code_endpoint": proc.get("cloud_code_endpoint", ""),
        "workspace_id": proc.get("workspace_id", ""),
    }
    for port, kind in classified.items():
        ports[kind] = port
    return csrf, ports


# Legacy static fallback (overridden at runtime by get_live_config)
LS_PORTS = {"lsp_jsonrpc": 39573, "http_grpc": 33615, "https_grpc": 36213, "extension_server": 40561}
CSRF_TOKEN = ""

RED = "\033[31m"; GREEN = "\033[32m"; YELLOW = "\033[33m"
CYAN = "\033[36m"; BOLD = "\033[1m"; RESET = "\033[0m"

_req_id = 0
_req_lock = threading.Lock()

def next_id():
    global _req_id
    with _req_lock:
        _req_id += 1
        return _req_id

def ts():
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]

def get_token():
    if not STATE_DB.exists():
        return None
    try:
        conn = sqlite3.connect(f"file:{STATE_DB}?mode=ro", uri=True)
        cur = conn.cursor()
        cur.execute("SELECT value FROM ItemTable WHERE key='antigravityAuthStatus'")
        row = cur.fetchone()
        conn.close()
        if row:
            return json.loads(row[0]).get("apiKey", "")
    except Exception:
        pass
    return None

def print_msg(direction, data, port=None, color=None):
    c = color or (GREEN if direction == "send" else CYAN)
    arrow = ">>>" if direction == "send" else "<<<"
    port_str = f":{port}" if port else ""
    txt = json.dumps(data) if isinstance(data, (dict, list)) else str(data)
    print(f"{c}[{ts()}] {arrow}{port_str}{RESET} {txt[:300]}")

def lsp_encode(obj):
    body = json.dumps(obj, separators=(",", ":")).encode("utf-8")
    return f"Content-Length: {len(body)}\r\n\r\n".encode() + body

def lsp_decode_stream(data: bytes):
    messages, buf = [], data
    while b"Content-Length:" in buf:
        try:
            hdr_end = buf.index(b"\r\n\r\n")
        except ValueError:
            break
        hdr = buf[:hdr_end].decode("ascii", errors="replace")
        cl = None
        for line in hdr.split("\r\n"):
            if line.lower().startswith("content-length:"):
                cl = int(line.split(":", 1)[1].strip())
        if cl is None:
            break
        body_start = hdr_end + 4
        if len(buf) < body_start + cl:
            break
        try:
            messages.append(json.loads(buf[body_start:body_start + cl]))
        except Exception:
            messages.append({"_raw": buf[body_start:body_start + cl].decode(errors="replace")})
        buf = buf[body_start + cl:]
    return messages, buf


class LSPConnection:
    def __init__(self, port, use_tls=False, token=None):
        self.port = port
        self.use_tls = use_tls
        self.token = token
        self.sock = None
        self.buf = b""
        self._lock = threading.Lock()
        self._pending = {}
        self._running = False
        self._on_message = None

    def connect(self, timeout=5):
        raw = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        raw.settimeout(timeout)
        raw.connect((LS_HOST, self.port))
        if self.use_tls:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            self.sock = ctx.wrap_socket(raw, server_hostname=LS_HOST)
        else:
            self.sock = raw
        self.sock.settimeout(None)
        self._running = True
        threading.Thread(target=self._recv_loop, daemon=True).start()
        return True

    def _recv_loop(self):
        while self._running:
            try:
                chunk = self.sock.recv(65536)
                if not chunk:
                    break
                with self._lock:
                    self.buf += chunk
                self._process()
            except Exception:
                break

    def _process(self):
        with self._lock:
            buf = self.buf
        msgs, remainder = lsp_decode_stream(buf)
        if msgs:
            with self._lock:
                self.buf = remainder
            for msg in msgs:
                self._dispatch(msg)
        elif buf.startswith(b"HTTP/"):
            # HTTP-wrapped response
            try:
                hdr_end = buf.index(b"\r\n\r\n")
                hdr = buf[:hdr_end].decode(errors="replace")
                cl = None
                for line in hdr.split("\r\n"):
                    if line.lower().startswith("content-length:"):
                        cl = int(line.split(":", 1)[1].strip())
                if cl:
                    body_start = hdr_end + 4
                    if len(buf) >= body_start + cl:
                        body = buf[body_start:body_start + cl]
                        with self._lock:
                            self.buf = buf[body_start + cl:]
                        try:
                            self._dispatch(json.loads(body))
                        except Exception:
                            pass
            except (ValueError, IndexError):
                pass

    def _dispatch(self, msg):
        print_msg("recv", msg, self.port)
        if self._on_message:
            self._on_message(msg)
        mid = msg.get("id")
        if mid is not None and mid in self._pending:
            ev, container = self._pending[mid]
            container.append(msg)
            ev.set()

    def send_raw(self, data: bytes):
        with self._lock:
            self.sock.sendall(data)

    def send_lsp(self, method, params=None, req_id=None):
        if req_id is None:
            req_id = next_id()
        msg = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            msg["params"] = params
        print_msg("send", msg, self.port)
        self.send_raw(lsp_encode(msg))
        return req_id

    def notify(self, method, params=None):
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        print_msg("send", msg, self.port)
        self.send_raw(lsp_encode(msg))

    def call(self, method, params=None, timeout=8):
        req_id = next_id()
        ev = threading.Event()
        container = []
        self._pending[req_id] = (ev, container)
        self.send_lsp(method, params, req_id)
        ev.wait(timeout)
        self._pending.pop(req_id, None)
        return container[0] if container else None

    def send_http(self, method, params=None, req_id=None):
        """Send JSON-RPC wrapped in HTTP POST (for CSRF-protected ports)."""
        if req_id is None:
            req_id = next_id()
        msg = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            msg["params"] = params
        body = json.dumps(msg, separators=(",", ":")).encode()
        hdrs = [
            "POST / HTTP/1.1",
            f"Host: {LS_HOST}:{self.port}",
            "Content-Type: application/vscode-jsonrpc; charset=utf-8",
            f"Content-Length: {len(body)}",
            f"X-CSRF-Token: {CSRF_TOKEN}",
            "X-Requested-With: XMLHttpRequest",
            "Connection: keep-alive",
        ]
        if self.token:
            hdrs.append(f"Authorization: Bearer {self.token}")
        req = "\r\n".join(hdrs) + "\r\n\r\n"
        print_msg("send", msg, self.port)
        self.send_raw(req.encode() + body)
        return req_id

    def close(self):
        self._running = False
        try:
            self.sock.close()
        except Exception:
            pass


def make_init_params(root="file:///tmp"):
    return {
        "processId": os.getpid(),
        "clientInfo": {"name": "HIGHGRAVITY", "version": "1.0"},
        "rootUri": root,
        "capabilities": {
            "textDocument": {
                "completion": {"completionItem": {"snippetSupport": True}},
                "hover": {}, "definition": {}, "references": {},
            },
            "workspace": {"applyEdit": True, "executeCommand": {}},
            "window": {"showMessage": {}},
        },
        "initializationOptions": {"highgravity": True},
    }


def probe_port(port, use_tls=False, token=None):
    print(f"\n{BOLD}--- Port {port} (tls={use_tls}) ---{RESET}")
    conn = LSPConnection(port, use_tls=use_tls, token=token)
    try:
        conn.connect(timeout=3)
    except Exception as e:
        print(f"  {RED}Failed: {e}{RESET}")
        return None

    print(f"  {GREEN}Connected{RESET}")
    r = conn.call("initialize", make_init_params(), timeout=5)
    if r and "result" in r:
        caps = r["result"].get("capabilities", {})
        info = r["result"].get("serverInfo", {})
        print(f"  {GREEN}Server: {info.get('name','?')} {info.get('version','')}{RESET}")
        print(f"  Capabilities: {list(caps.keys())}")
        conn.notify("initialized", {})
        time.sleep(0.2)

        # Probe custom methods
        custom = [
            ("exa/getStatus", {}),
            ("exa/getModelStatuses", {}),
            ("exa/heartbeat", {"metadata": {"ide_name": "HIGHGRAVITY", "ide_version": "1.0"}}),
            ("exa/getCompletions", {
                "metadata": {"ide_name": "HIGHGRAVITY", "ide_version": "1.0"},
                "document": {
                    "text": "def hello():\n    pass\n",
                    "editor_language": "python",
                    "language": 3,
                    "cursor_position": {"row": 1, "col": 4},
                    "line_ending": "\n",
                    "absolute_path": "/tmp/test.py",
                    "relative_path": "test.py",
                },
                "editor_options": {"tab_size": 4, "insert_spaces": True},
            }),
            ("exa/getModelResponse", {}),
            ("exa/captureScreenshot", {}),
            ("exa/getRevertPreview", {}),
            ("workspace/executeCommand", {"command": "exa.getStatus", "arguments": []}),
            ("workspace/executeCommand", {"command": "antigravity.getStatus", "arguments": []}),
            ("$/cancelRequest", {"id": 0}),
        ]
        print(f"\n  {BOLD}Custom method probe:{RESET}")
        for method, params in custom:
            r2 = conn.call(method, params, timeout=3)
            if r2:
                err = r2.get("error", {})
                if err.get("code") == -32601:
                    print(f"    {YELLOW}{method}: NOT_FOUND{RESET}")
                elif err:
                    print(f"    {CYAN}{method}: ERR {err.get('code')} — {str(err.get('message',''))[:60]}{RESET}")
                else:
                    print(f"    {GREEN}{method}: OK — {str(r2.get('result',''))[:80]}{RESET}")
            else:
                print(f"    {method}: (no response)")
        conn.close()
        return caps
    else:
        print(f"  {YELLOW}No LSP response — trying HTTP mode{RESET}")
        conn.close()
        # Retry with HTTP wrapping
        conn2 = LSPConnection(port, use_tls=use_tls, token=token)
        try:
            conn2.connect(timeout=3)
            conn2.send_http("initialize", make_init_params())
            time.sleep(2)
            conn2.close()
        except Exception as e:
            print(f"  HTTP mode: {e}")
        return None


def probe_all(token=None, live_ports=None):
    print(f"{BOLD}HIGHGRAVITY — LSP Probe{RESET}")
    print(f"Token: {(token or '')[:20]}...\n")
    ports_to_probe = {}
    if live_ports:
        for kind in ("lsp_jsonrpc", "http_grpc", "https_grpc", "extension_server", "unknown"):
            if kind in live_ports:
                ports_to_probe[kind] = live_ports[kind]
    if not ports_to_probe:
        ports_to_probe = LS_PORTS
    results = {}
    for name, port in ports_to_probe.items():
        for tls in [False, True]:
            caps = probe_port(port, use_tls=tls, token=token)
            if caps is not None:
                results[f"{name}:{port}"] = caps
                break
    print(f"\n{BOLD}Summary:{RESET}")
    for k, v in results.items():
        print(f"  {GREEN}{k}: {len(v)} capabilities{RESET}")
    if not results:
        print(f"  {YELLOW}No LSP responses. Server may use custom framing.{RESET}")
        print(f"  Try: python3 lsp_sniffer.py --sniff")


class LSPProxy:
    """Transparent TCP proxy — logs all LSP traffic between extension and server."""

    def __init__(self, listen_port, target_port, log_dir=None):
        self.listen_port = listen_port
        self.target_port = target_port
        self.log_dir = Path(log_dir) if log_dir else FINDINGS_DIR
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.running = True
        ts_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.log_file = open(self.log_dir / f"lsp_proxy_{target_port}_{ts_str}.jsonl", "w")

    def _log(self, direction, data):
        entry = {"ts": datetime.now(timezone.utc).isoformat(), "dir": direction, "port": self.target_port}
        entry["msg"] = data if isinstance(data, (dict, list)) else {"raw": str(data)[:2000]}
        self.log_file.write(json.dumps(entry) + "\n")
        self.log_file.flush()

    def _pipe(self, src, dst, direction):
        buf = b""
        while self.running:
            try:
                chunk = src.recv(65536)
                if not chunk:
                    break
                dst.sendall(chunk)
                buf += chunk
                msgs, buf = lsp_decode_stream(buf)
                for msg in msgs:
                    color = GREEN if "client" in direction else CYAN
                    print_msg("send" if "client" in direction else "recv", msg, self.target_port, color)
                    self._log(direction, msg)
                    method = msg.get("method", "")
                    if any(x in method for x in ["Completion", "Chat", "Generate", "Agent", "exa/"]):
                        print(f"  {YELLOW}[AGENT METHOD] {method}{RESET}")
                    if "Bearer" in str(msg):
                        print(f"  {RED}[OAUTH TOKEN IN MESSAGE]{RESET}")
                    # Rate limit detection
                    if any(x in str(msg).lower() for x in ["rate", "quota", "exhausted", "429"]):
                        print(f"  {RED}[RATE LIMIT SIGNAL]{RESET}")
            except Exception:
                break

    def handle(self, client):
        try:
            target = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            target.connect((LS_HOST, self.target_port))
        except Exception as e:
            print(f"[!] Cannot reach :{self.target_port}: {e}")
            client.close()
            return
        print(f"{GREEN}[+] Proxy: client → :{self.target_port}{RESET}")
        t1 = threading.Thread(target=self._pipe, args=(client, target, "client→server"), daemon=True)
        t2 = threading.Thread(target=self._pipe, args=(target, client, "server→client"), daemon=True)
        t1.start(); t2.start()
        t1.join(); t2.join()
        client.close(); target.close()

    def run(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("127.0.0.1", self.listen_port))
        srv.listen(5)
        print(f"{GREEN}[*] LSP Proxy :{self.listen_port} → :{self.target_port}{RESET}")
        print(f"[*] Log: {self.log_file.name}")
        print(f"[*] Redirect with:")
        print(f"    sudo iptables -t nat -A OUTPUT -p tcp --dport {self.target_port} -j REDIRECT --to-port {self.listen_port}")
        print()
        while self.running:
            srv.settimeout(1.0)
            try:
                client, _ = srv.accept()
                threading.Thread(target=self.handle, args=(client,), daemon=True).start()
            except socket.timeout:
                continue
            except Exception as e:
                if self.running:
                    print(f"[!] {e}")
                break
        srv.close()
        self.log_file.close()


def monitor_lsp(port, token=None):
    print(f"{BOLD}HIGHGRAVITY — LSP Monitor :{port}{RESET}")
    conn = LSPConnection(port, token=token)
    try:
        conn.connect(timeout=5)
    except Exception as e:
        print(f"[!] {e}")
        return
    print(f"{GREEN}[+] Connected. Monitoring (Ctrl+C to stop)...{RESET}\n")
    conn.send_lsp("initialize", make_init_params())
    time.sleep(0.5)
    conn.notify("initialized", {})
    try:
        while True:
            time.sleep(0.1)
    except KeyboardInterrupt:
        pass
    conn.close()


def query_agent_status(token=None, live_ports=None):
    print(f"{BOLD}HIGHGRAVITY — Agent Status{RESET}\n")
    ports_to_probe = {}
    if live_ports:
        for kind in ("lsp_jsonrpc", "http_grpc", "https_grpc", "extension_server", "unknown"):
            if kind in live_ports:
                ports_to_probe[kind] = live_ports[kind]
    if not ports_to_probe:
        ports_to_probe = LS_PORTS
    for name, port in ports_to_probe.items():
        print(f"[*] {name} :{port}")
        conn = LSPConnection(port, token=token)
        try:
            conn.connect(timeout=3)
        except Exception:
            print(f"  {RED}refused{RESET}")
            continue
        r = conn.call("initialize", make_init_params(), timeout=5)
        if not r or "result" not in r:
            print(f"  {YELLOW}no init response{RESET}")
            conn.close()
            continue
        conn.notify("initialized", {})
        print(f"  {GREEN}connected{RESET}")
        for method, params in [
            ("exa/getStatus", {}),
            ("exa/getModelStatuses", {}),
            ("exa/heartbeat", {"metadata": {"ide_name": "HIGHGRAVITY", "ide_version": "1.0"}}),
            ("workspace/executeCommand", {"command": "exa.getStatus", "arguments": []}),
        ]:
            r2 = conn.call(method, params, timeout=3)
            if r2:
                err = r2.get("error", {})
                if err.get("code") == -32601:
                    print(f"  {YELLOW}{method}: not found{RESET}")
                elif err:
                    print(f"  {CYAN}{method}: {str(err.get('message',''))[:80]}{RESET}")
                else:
                    print(f"  {GREEN}{method}: {str(r2.get('result',''))[:120]}{RESET}")
            else:
                print(f"  {method}: timeout")
        conn.close()
        print()


def send_method(method, params_json, port, token=None):
    params = json.loads(params_json) if params_json else {}
    print(f"{BOLD}HIGHGRAVITY — Send {method} → :{port}{RESET}\n")
    conn = LSPConnection(port, token=token)
    try:
        conn.connect(timeout=5)
    except Exception as e:
        print(f"[!] {e}")
        return
    r = conn.call("initialize", make_init_params(), timeout=5)
    if r and "result" in r:
        conn.notify("initialized", {})
    r2 = conn.call(method, params, timeout=10)
    if r2:
        print(f"\n{GREEN}Response:{RESET}")
        print(json.dumps(r2, indent=2))
    else:
        print(f"{YELLOW}No response{RESET}")
    conn.close()


def main():
    parser = argparse.ArgumentParser(description="HIGHGRAVITY LSP Sniffer & Client")
    parser.add_argument("--probe", action="store_true", help="Probe all LSP ports")
    parser.add_argument("--sniff", action="store_true", help="Transparent proxy sniffer")
    parser.add_argument("--monitor", action="store_true", help="Passive monitor mode")
    parser.add_argument("--agent-status", action="store_true", help="Query agent/model state")
    parser.add_argument("--send", metavar="METHOD", help="Send raw JSON-RPC method")
    parser.add_argument("--params", metavar="JSON", help="JSON params for --send")
    parser.add_argument("--complete", nargs=3, metavar=("FILE", "LINE", "COL"),
                        help="Trigger completion probe")
    parser.add_argument("--port", type=int, default=None,
                        help="Target port (default: auto-discovered)")
    parser.add_argument("--proxy-port", type=int, default=49573,
                        help="Proxy listen port for --sniff mode")
    parser.add_argument("--token", help="Override OAuth token")
    parser.add_argument("--log-dir", default=str(FINDINGS_DIR))
    parser.add_argument("--info", action="store_true", help="Show live process/port/CSRF info and exit")
    args = parser.parse_args()

    # Auto-discover live CSRF token and ports from running Antigravity process
    csrf, live_ports = get_live_config()
    if live_ports:
        pid  = live_ports.get("pid", "?")
        ep   = live_ports.get("cloud_code_endpoint", "")
        ws   = live_ports.get("workspace_id", "")
        lsp  = live_ports.get("lsp_jsonrpc", "?")
        hg   = live_ports.get("http_grpc", "?")
        tg   = live_ports.get("https_grpc", "?")
        ext  = live_ports.get("extension_server_port", "?")
        print(f"[*] Antigravity LS  PID={pid}  CSRF={csrf}")
        print(f"    LSP={lsp}  HTTP-gRPC={hg}  HTTPS-gRPC={tg}  ExtSrv={ext}")
        if ep:  print(f"    endpoint={ep}")
        if ws:  print(f"    workspace={ws}")
    else:
        print(f"[!] Antigravity language server not found — is it running?")

    if args.info:
        return

    token = args.token or get_token()
    if token:
        print(f"[*] Token: {token[:20]}...{token[-8:]} ({len(token)} chars)")
    else:
        print(f"[!] No token found — some methods may fail")

    # Resolve target port: explicit > live lsp_jsonrpc > fallback
    default_port = (live_ports.get("lsp_jsonrpc") if live_ports else None) or 39573
    target_port = args.port or default_port

    if args.probe:
        probe_all(token, live_ports)
    elif args.sniff:
        proxy = LSPProxy(args.proxy_port, target_port, args.log_dir)
        signal.signal(signal.SIGINT, lambda *_: setattr(proxy, "running", False) or sys.exit(0))
        proxy.run()
    elif args.monitor:
        monitor_lsp(target_port, token)
    elif args.agent_status:
        query_agent_status(token, live_ports)
    elif args.send:
        send_method(args.send, args.params, target_port, token)
    elif args.complete:
        file_path, line, col = args.complete
        # inline completion probe
        conn = LSPConnection(target_port, token=token)
        try:
            conn.connect(timeout=5)
            r = conn.call("initialize", make_init_params(f"file://{Path(file_path).parent}"), timeout=5)
            if r and "result" in r:
                conn.notify("initialized", {})
                text = Path(file_path).read_text() if Path(file_path).exists() else "def hello():\n    "
                conn.notify("textDocument/didOpen", {
                    "textDocument": {"uri": f"file://{file_path}", "languageId": "python",
                                     "version": 1, "text": text}
                })
                time.sleep(0.2)
                r2 = conn.call("textDocument/completion", {
                    "textDocument": {"uri": f"file://{file_path}"},
                    "position": {"line": int(line), "character": int(col)},
                    "context": {"triggerKind": 1},
                }, timeout=10)
                if r2:
                    items = r2.get("result", {})
                    if isinstance(items, dict):
                        items = items.get("items", [])
                    print(f"\n{GREEN}[+] {len(items)} completions:{RESET}")
                    for item in items[:20]:
                        print(f"  [{item.get('kind','?')}] {item.get('label','?')} — {item.get('detail','')[:60]}")
        except Exception as e:
            print(f"[!] {e}")
        finally:
            conn.close()
    else:
        parser.print_help()
        print(f"\n{YELLOW}Quick start: python3 lsp_sniffer.py --probe{RESET}")


if __name__ == "__main__":
    main()

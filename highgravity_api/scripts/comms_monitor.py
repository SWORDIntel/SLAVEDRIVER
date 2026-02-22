#!/usr/bin/env python3
"""
HIGHGRAVITY — Agent Communications Monitor.

Intercepts ALL traffic between the Antigravity extension and its language
server by acting as a transparent TCP proxy on all three ports simultaneously:
  - LSP JSON-RPC port  (workspace sync, method dispatch)
  - HTTP gRPC port     (completions, chat, agent commands)
  - HTTPS gRPC port    (TLS — uses iptables redirect + cert swap)

Every message is decoded, logged to findings/comms_<ts>.jsonl, and printed
in real-time with color-coded direction and type tagging.

Usage:
    python3 comms_monitor.py                  # proxy all discovered ports
    python3 comms_monitor.py --port 46003     # proxy specific port only
    python3 comms_monitor.py --no-proxy       # passive poll mode (no iptables)
    python3 comms_monitor.py --replay FILE    # replay a captured session
    python3 comms_monitor.py --tail           # tail existing log files
"""

import argparse
import glob
import json
import os
import signal
import socket
import ssl
import struct
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR   = Path(__file__).parent.resolve()
FINDINGS_DIR = SCRIPT_DIR / "findings"
LS_HOST      = "127.0.0.1"

GREEN  = "\033[32m"; RED    = "\033[31m"; YELLOW = "\033[33m"
CYAN   = "\033[36m"; MAGENTA= "\033[35m"; BOLD   = "\033[1m"
DIM    = "\033[2m";  RESET  = "\033[0m"

ANTIGRAVITY_MARKERS = ["daily-cloudcode-pa.googleapis.com", "antigravity"]

# ─── Process discovery (same as lsp_sniffer) ─────────────────────────────────

def discover_ls():
    results = []
    for path in glob.glob("/proc/*/cmdline"):
        try:
            pid = int(path.split("/")[2])
            raw = open(path, "rb").read()
            args = [a.decode(errors="replace") for a in raw.split(b"\x00")]
            if "language_server_linux_x64" not in args[0]:
                continue
            full = " ".join(args)
            if not any(m in full.lower() for m in ANTIGRAVITY_MARKERS):
                continue
            cfg = {"pid": pid}
            for i, a in enumerate(args):
                if a == "--csrf_token" and i+1 < len(args):
                    cfg["csrf_token"] = args[i+1]
                elif a == "--extension_server_port" and i+1 < len(args):
                    cfg["extension_server_port"] = int(args[i+1])
                elif a == "--cloud_code_endpoint" and i+1 < len(args):
                    cfg["cloud_code_endpoint"] = args[i+1]
                elif a == "--workspace_id" and i+1 < len(args):
                    cfg["workspace_id"] = args[i+1]
            results.append(cfg)
        except Exception:
            continue
    return sorted(results, key=lambda x: x["pid"])


def get_pid_ports(pid):
    ports = []
    try:
        r = subprocess.run(["ss", "-tlnp", f"pid={pid}"],
                           capture_output=True, text=True, timeout=3)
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


def classify_port(port, ext_port=None):
    if ext_port and port == ext_port:
        return "extension_server"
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
        if b"HTTPS server" in resp or b"400 Bad" in resp:
            return "https_grpc"
    except Exception:
        pass
    return "lsp_jsonrpc"


# ─── Message decoders ─────────────────────────────────────────────────────────

def decode_lsp_stream(data: bytes):
    """Decode LSP Content-Length framed messages."""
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
            messages.append({"_raw": buf[body_start:body_start + cl].decode(errors="replace")[:500]})
        buf = buf[body_start + cl:]
    return messages, buf


def decode_grpc_stream(data: bytes):
    """Decode gRPC length-prefixed frames from chunked HTTP/1.1 body."""
    messages = []
    # Strip HTTP headers if present
    if data.startswith(b"HTTP/"):
        try:
            hdr_end = data.index(b"\r\n\r\n") + 4
            data = data[hdr_end:]
        except ValueError:
            return messages

    # Unchunk if chunked transfer encoding
    unchunked = b""
    i = 0
    while i < len(data):
        nl = data.find(b"\r\n", i)
        if nl == -1:
            unchunked += data[i:]
            break
        try:
            chunk_size = int(data[i:nl], 16)
        except ValueError:
            unchunked += data[i:]
            break
        if chunk_size == 0:
            break
        unchunked += data[nl+2:nl+2+chunk_size]
        i = nl + 2 + chunk_size + 2

    # Parse gRPC frames: [compressed:1][length:4][body:N]
    pos = 0
    while pos + 5 <= len(unchunked):
        compressed = unchunked[pos]
        length = struct.unpack(">I", unchunked[pos+1:pos+5])[0]
        if length > 10_000_000:
            break
        body = unchunked[pos+5:pos+5+length]
        messages.append({
            "_grpc_frame": True,
            "_compressed": bool(compressed),
            "_length": length,
            "_hex": body[:64].hex(),
            "_strings": _extract_strings(body),
        })
        pos += 5 + length

    return messages


def decode_http_response(data: bytes):
    """Decode HTTP response including gRPC trailers."""
    if not data.startswith(b"HTTP/"):
        return None
    try:
        lines = data.split(b"\r\n")
        status_line = lines[0].decode(errors="replace")
        headers = {}
        for line in lines[1:]:
            if b":" in line:
                k, v = line.split(b":", 1)
                headers[k.decode(errors="replace").lower().strip()] = v.decode(errors="replace").strip()
        return {
            "_http_status": status_line,
            "_headers": headers,
            "_grpc_status": headers.get("grpc-status", ""),
            "_grpc_message": headers.get("grpc-message", ""),
        }
    except Exception:
        return None


def _extract_strings(data: bytes, min_len=4):
    strings, cur = [], bytearray()
    for b in data:
        if 0x20 <= b < 0x7f:
            cur.append(b)
        else:
            if len(cur) >= min_len:
                strings.append(cur.decode())
            cur = bytearray()
    if len(cur) >= min_len:
        strings.append(cur.decode())
    return strings[:20]


def tag_message(msg, direction):
    """Add semantic tags to a decoded message."""
    s = json.dumps(msg) if isinstance(msg, dict) else str(msg)
    tags = []
    if any(x in s for x in ["ya29.", "Bearer", "apiKey", "api_key"]):
        tags.append("OAUTH_TOKEN")
    if any(x in s.lower() for x in ["rate", "quota", "exhausted", "429", "ratelimit"]):
        tags.append("RATE_LIMIT")
    if any(x in s for x in ["GenerateChat", "GenerateCode", "CompleteCode",
                              "InternalAtomicAgenticChat", "GetChatMessage", "GetCompletions"]):
        tags.append("AGENT_CALL")
    if any(x in s for x in ["ListModelConfigs", "GetModelStatuses", "ListAgents"]):
        tags.append("MODEL_INFO")
    if any(x in s.lower() for x in ["error", "exception", "failed", "unavailable"]):
        tags.append("ERROR")
    if any(x in s for x in ["csrf", "CSRF", "x-codeium-csrf"]):
        tags.append("CSRF")
    return tags


# ─── Logger ───────────────────────────────────────────────────────────────────

class CommsLogger:
    def __init__(self, log_dir=None):
        d = Path(log_dir) if log_dir else FINDINGS_DIR
        d.mkdir(parents=True, exist_ok=True)
        ts_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.path = d / f"comms_{ts_str}.jsonl"
        self._f = open(self.path, "w")
        self._lock = threading.Lock()
        self.counts = {"send": 0, "recv": 0, "agent_calls": 0, "rate_limits": 0, "tokens_seen": 0}
        print(f"[*] Logging to {self.path}")

    def log(self, direction, port, port_type, msg, tags=None):
        tags = tags or []
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "dir": direction,
            "port": port,
            "port_type": port_type,
            "tags": tags,
            "msg": msg if isinstance(msg, dict) else {"_raw": str(msg)[:2000]},
        }
        with self._lock:
            self._f.write(json.dumps(entry) + "\n")
            self._f.flush()
            self.counts[direction] = self.counts.get(direction, 0) + 1
            if "AGENT_CALL" in tags:
                self.counts["agent_calls"] += 1
            if "RATE_LIMIT" in tags:
                self.counts["rate_limits"] += 1
            if "OAUTH_TOKEN" in tags:
                self.counts["tokens_seen"] += 1

    def close(self):
        self._f.close()

    def print_stats(self):
        c = self.counts
        print(f"\n[*] Stats: sent={c['send']} recv={c['recv']} "
              f"agent_calls={c['agent_calls']} rate_limits={c['rate_limits']} "
              f"tokens_seen={c['tokens_seen']}")


# ─── Proxy ────────────────────────────────────────────────────────────────────

class PortProxy:
    """Transparent TCP proxy for one port. Logs all traffic bidirectionally."""

    def __init__(self, listen_port, target_port, port_type, logger, csrf_token=""):
        self.listen_port = listen_port
        self.target_port = target_port
        self.port_type   = port_type
        self.logger      = logger
        self.csrf_token  = csrf_token
        self.running     = True
        self._srv        = None

    def _color(self, direction):
        return GREEN if direction == "send" else CYAN

    def _print(self, direction, port, tags, msg):
        c = self._color(direction)
        arrow = ">>>" if direction == "send" else "<<<"
        tag_str = f" {YELLOW}[{','.join(tags)}]{RESET}" if tags else ""
        ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        if isinstance(msg, dict):
            method = msg.get("method", "")
            mid    = msg.get("id", "")
            err    = msg.get("error", {})
            result = msg.get("result", "")
            if method:
                summary = f"{BOLD}{method}{RESET}({mid})"
            elif err:
                summary = f"{RED}ERR {err.get('code')} {str(err.get('message',''))[:60]}{RESET}"
            elif "_grpc_frame" in msg:
                summary = f"gRPC frame {msg['_length']}b  {msg['_strings'][:3]}"
            elif "_http_status" in msg:
                summary = f"{msg['_http_status']}  gRPC={msg.get('_grpc_status','?')}"
            else:
                summary = str(result)[:80] if result else str(msg)[:80]
        else:
            summary = str(msg)[:100]
        print(f"{c}[{ts}] {arrow}:{port}{RESET}{tag_str} {summary}")

    def _pipe(self, src, dst, direction):
        buf = b""
        while self.running:
            try:
                chunk = src.recv(65536)
                if not chunk:
                    break
                dst.sendall(chunk)
                buf += chunk
                self._decode_and_log(buf, direction)
                buf = b""  # reset after each chunk (messages may span chunks but log raw)
            except Exception:
                break

    def _decode_and_log(self, data, direction):
        port = self.target_port
        ptype = self.port_type

        if ptype == "lsp_jsonrpc":
            msgs, _ = decode_lsp_stream(data)
            for msg in msgs:
                tags = tag_message(msg, direction)
                self._print(direction, port, tags, msg)
                self.logger.log(direction, port, ptype, msg, tags)
        elif ptype in ("http_grpc", "https_grpc"):
            if direction == "recv":
                http_info = decode_http_response(data)
                if http_info:
                    tags = tag_message(http_info, direction)
                    self._print(direction, port, tags, http_info)
                    self.logger.log(direction, port, ptype, http_info, tags)
                grpc_msgs = decode_grpc_stream(data)
                for msg in grpc_msgs:
                    tags = tag_message(msg, direction)
                    self._print(direction, port, tags, msg)
                    self.logger.log(direction, port, ptype, msg, tags)
            else:
                # Outgoing: log raw HTTP request headers + gRPC body
                raw_str = data.decode(errors="replace")
                lines = raw_str.split("\r\n")
                req_info = {
                    "_http_request": lines[0] if lines else "",
                    "_headers": {l.split(":", 1)[0].lower(): l.split(":", 1)[1].strip()
                                 for l in lines[1:] if ":" in l},
                }
                tags = tag_message(req_info, direction)
                self._print(direction, port, tags, req_info)
                self.logger.log(direction, port, ptype, req_info, tags)
        else:
            # Unknown — log raw strings
            strings = _extract_strings(data)
            if strings:
                msg = {"_raw_strings": strings}
                tags = tag_message(msg, direction)
                self._print(direction, port, tags, msg)
                self.logger.log(direction, port, ptype, msg, tags)

    def handle_client(self, client_sock):
        try:
            target = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            target.connect((LS_HOST, self.target_port))
        except Exception as e:
            print(f"[!] Cannot reach :{self.target_port}: {e}")
            client_sock.close()
            return
        print(f"{GREEN}[+] Proxy connection: :{self.listen_port} → :{self.target_port}{RESET}")
        t1 = threading.Thread(target=self._pipe, args=(client_sock, target, "send"), daemon=True)
        t2 = threading.Thread(target=self._pipe, args=(target, client_sock, "recv"), daemon=True)
        t1.start(); t2.start()
        t1.join(); t2.join()
        client_sock.close()
        target.close()

    def run(self):
        self._srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._srv.bind((LS_HOST, self.listen_port))
        self._srv.listen(10)
        print(f"[*] Proxy :{self.listen_port} → :{self.target_port} ({self.port_type})")
        while self.running:
            self._srv.settimeout(1.0)
            try:
                client, addr = self._srv.accept()
                threading.Thread(target=self.handle_client, args=(client,), daemon=True).start()
            except socket.timeout:
                continue
            except Exception as e:
                if self.running:
                    print(f"[!] {e}")
                break
        self._srv.close()

    def stop(self):
        self.running = False
        if self._srv:
            try:
                self._srv.close()
            except Exception:
                pass


# ─── Passive poll monitor (no iptables) ──────────────────────────────────────

def passive_monitor(csrf, ports, logger, interval=2):
    """Poll gRPC endpoints directly and log responses. No iptables needed."""
    http_port = ports.get("http_grpc")
    if not http_port:
        print("[!] No HTTP gRPC port found")
        return

    svc = "exa.language_server_pb.LanguageServerService"
    methods = [
        ("GetStatus",        b""),
        ("GetModelStatuses", b""),
        ("Heartbeat",        b""),
    ]

    print(f"{BOLD}[*] Passive monitor → :{http_port}  CSRF={csrf[:8]}...{RESET}")
    print(f"[*] Polling every {interval}s\n")

    call_count = 0
    while True:
        for method, body in methods:
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(3)
                s.connect((LS_HOST, http_port))
                frame = struct.pack(">BI", 0, len(body)) + body
                req = (
                    f"POST /{svc}/{method} HTTP/1.1\r\n"
                    f"Host: {LS_HOST}:{http_port}\r\n"
                    "Content-Type: application/grpc\r\n"
                    f"Content-Length: {len(frame)}\r\n"
                    "TE: trailers\r\n"
                    f"x-codeium-csrf-token: {csrf}\r\n\r\n"
                ).encode() + frame
                s.sendall(req)
                data = b""
                try:
                    while True:
                        chunk = s.recv(65536)
                        if not chunk:
                            break
                        data += chunk
                        if b"grpc-status" in data.lower():
                            break
                except Exception:
                    pass
                s.close()

                call_count += 1
                http_info = decode_http_response(data)
                grpc_msgs = decode_grpc_stream(data)

                ts_str = datetime.now().strftime("%H:%M:%S")
                gs = (http_info or {}).get("_grpc_status", "?")
                gm = (http_info or {}).get("_grpc_message", "")
                body_frames = len(grpc_msgs)

                color = GREEN if gs == "0" else RED if gs not in ("?", "") else YELLOW
                print(f"{color}[{ts_str}] {method:<25} gRPC={gs} frames={body_frames} {gm[:60]}{RESET}")

                entry = {
                    "method": method,
                    "grpc_status": gs,
                    "grpc_message": gm,
                    "frames": body_frames,
                    "call_count": call_count,
                }
                tags = []
                if gs not in ("0", "?", ""):
                    tags.append("ERROR")
                if "rate" in gm.lower() or "quota" in gm.lower():
                    tags.append("RATE_LIMIT")
                logger.log("recv", http_port, "http_grpc", entry, tags)

            except Exception as e:
                print(f"[!] {method}: {e}")

        time.sleep(interval)


# ─── Tail existing logs ───────────────────────────────────────────────────────

def tail_logs(log_dir=None):
    d = Path(log_dir) if log_dir else FINDINGS_DIR
    logs = sorted(d.glob("comms_*.jsonl"), key=lambda f: f.stat().st_mtime, reverse=True)
    if not logs:
        print("[!] No comms logs found")
        return
    log = logs[0]
    print(f"[*] Tailing {log}\n")
    with open(log) as f:
        f.seek(0, 2)  # seek to end
        while True:
            line = f.readline()
            if not line:
                time.sleep(0.1)
                continue
            try:
                entry = json.loads(line)
                direction = entry.get("dir", "?")
                port      = entry.get("port", "?")
                ptype     = entry.get("port_type", "?")
                tags      = entry.get("tags", [])
                msg       = entry.get("msg", {})
                ts_str    = entry.get("ts", "")[:19]
                arrow = ">>>" if direction == "send" else "<<<"
                color = GREEN if direction == "send" else CYAN
                tag_str = f" {YELLOW}[{','.join(tags)}]{RESET}" if tags else ""
                method = msg.get("method", msg.get("_http_request", ""))[:60]
                print(f"{color}[{ts_str}] {arrow}:{port} ({ptype}){RESET}{tag_str} {method}")
            except Exception:
                print(line.strip())


# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="HIGHGRAVITY Agent Comms Monitor")
    parser.add_argument("--port", type=int, help="Monitor specific port only")
    parser.add_argument("--no-proxy", action="store_true",
                        help="Passive poll mode (no iptables, no proxy)")
    parser.add_argument("--interval", type=float, default=2.0,
                        help="Poll interval for passive mode")
    parser.add_argument("--tail", action="store_true", help="Tail existing log")
    parser.add_argument("--log-dir", default=str(FINDINGS_DIR))
    args = parser.parse_args()

    if args.tail:
        tail_logs(args.log_dir)
        return

    # Discover live LS
    procs = discover_ls()
    if not procs:
        print("[!] No Antigravity LS running")
        sys.exit(1)
    proc = procs[-1]
    pid  = proc["pid"]
    csrf = proc.get("csrf_token", "")
    ext_port = proc.get("extension_server_port")

    raw_ports = get_pid_ports(pid)
    ports = {}
    for p in raw_ports:
        kind = classify_port(p, ext_port)
        ports[kind] = p

    print(f"{BOLD}HIGHGRAVITY — Agent Comms Monitor{RESET}")
    print(f"  PID={pid}  CSRF={csrf}")
    print(f"  Ports: {ports}\n")

    logger = CommsLogger(args.log_dir)

    def _stop(*_):
        print(f"\n[*] Stopping...")
        logger.print_stats()
        logger.close()
        for proxy in proxies:
            proxy.stop()
        sys.exit(0)
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    proxies = []

    if args.no_proxy:
        passive_monitor(csrf, ports, logger, args.interval)
        return

    # Proxy mode: pick listen ports offset by +10000
    target_ports = {}
    if args.port:
        kind = classify_port(args.port, ext_port)
        target_ports[args.port] = kind
    else:
        for kind, port in ports.items():
            if kind != "extension_server":
                target_ports[port] = kind

    if not target_ports:
        print("[!] No proxyable ports found — try --no-proxy")
        sys.exit(1)

    print(f"{YELLOW}[!] Proxy mode: redirect traffic with iptables:{RESET}")
    for port, kind in target_ports.items():
        listen = port + 10000
        print(f"    sudo iptables -t nat -A OUTPUT -p tcp --dport {port} "
              f"-j REDIRECT --to-port {listen}")
    print(f"    sudo iptables -t nat -F OUTPUT  # to clear\n")

    for port, kind in target_ports.items():
        listen = port + 10000
        proxy = PortProxy(listen, port, kind, logger, csrf)
        proxies.append(proxy)
        t = threading.Thread(target=proxy.run, daemon=True)
        t.start()

    print(f"\n{GREEN}[+] All proxies running. Waiting for connections...{RESET}")
    print(f"[*] Log: {logger.path}")
    print(f"[*] Ctrl+C to stop\n")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        _stop()


if __name__ == "__main__":
    main()

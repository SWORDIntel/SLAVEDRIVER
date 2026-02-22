"""Connection management and pooling for LSP/gRPC communication."""

import json
import socket
import ssl
import struct
import threading
import time
import uuid
from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass, field
from queue import Queue


@dataclass
class ConnectionHealth:
    """Health status of a connection."""
    healthy: bool = True
    last_used: float = field(default_factory=time.time)
    error_count: int = 0
    success_count: int = 0
    avg_response_time: float = 0.0
    created_at: float = field(default_factory=time.time)
    
    @property
    def age_seconds(self) -> float:
        return time.time() - self.created_at
    
    @property
    def idle_seconds(self) -> float:
        return time.time() - self.last_used
    
    @property
    def success_rate(self) -> float:
        total = self.success_count + self.error_count
        if total == 0:
            return 1.0
        return self.success_count / total


class LSPConnection:
    """LSP JSON-RPC connection with HTTP wrapper support."""
    
    def __init__(self, port: int, host: str = '127.0.0.1', 
                 use_tls: bool = False, token: Optional[str] = None,
                 csrf_token: Optional[str] = None):
        self.port = port
        self.host = host
        self.use_tls = use_tls
        self.token = token
        self.csrf_token = csrf_token
        self.sock: Optional[socket.socket] = None
        self._buf = b""
        self._lock = threading.Lock()
        self._pending: Dict[int, tuple] = {}
        self._running = False
        self._on_message: Optional[Callable[[Dict], None]] = None
        self._req_id = 0
        self.health = ConnectionHealth()
        self.conn_id = str(uuid.uuid4())[:8]
        
    def connect(self, timeout: float = 5.0) -> bool:
        """Establish connection to LSP server."""
        try:
            raw = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            raw.settimeout(timeout)
            raw.connect((self.host, self.port))
            
            if self.use_tls:
                ctx = ssl.create_default_context()
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
                self.sock = ctx.wrap_socket(raw, server_hostname=self.host)
            else:
                self.sock = raw
                
            self.sock.settimeout(None)
            self._running = True
            threading.Thread(target=self._recv_loop, daemon=True).start()
            self.health.healthy = True
            return True
        except Exception as e:
            self.health.healthy = False
            self.health.error_count += 1
            raise ConnectionError(f"Failed to connect to {self.host}:{self.port}: {e}")
    
    def _recv_loop(self):
        """Background receive loop."""
        while self._running:
            try:
                chunk = self.sock.recv(65536)
                if not chunk:
                    break
                with self._lock:
                    self._buf += chunk
                self._process()
            except Exception:
                break
        self._running = False
        self.health.healthy = False
    
    def _process(self):
        """Process buffered data into messages."""
        with self._lock:
            buf = self._buf
        
        messages, remainder = self._decode_stream(buf)
        if messages:
            with self._lock:
                self._buf = remainder
            for msg in messages:
                self._dispatch(msg)
        elif buf.startswith(b"HTTP/"):
            # HTTP-wrapped response
            self._process_http_response(buf)
    
    def _decode_stream(self, data: bytes) -> tuple:
        """Decode LSP JSON-RPC messages from byte stream."""
        messages = []
        buf = data
        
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
    
    def _process_http_response(self, buf: bytes):
        """Process HTTP-wrapped response."""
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
                        self._buf = buf[body_start + cl:]
                    try:
                        msg = json.loads(body)
                        self._dispatch(msg)
                    except Exception:
                        pass
        except (ValueError, IndexError):
            pass
    
    def _dispatch(self, msg: Dict):
        """Dispatch received message."""
        if self._on_message:
            self._on_message(msg)
        
        mid = msg.get("id")
        if mid is not None and mid in self._pending:
            ev, container = self._pending[mid]
            container.append(msg)
            ev.set()
    
    def _encode(self, msg: Dict) -> bytes:
        """Encode message to LSP format."""
        body = json.dumps(msg, separators=(",", ":")).encode()
        return f"Content-Length: {len(body)}\r\n\r\n".encode() + body
    
    def _next_id(self) -> int:
        """Get next request ID."""
        self._req_id += 1
        return self._req_id
    
    def send_raw(self, data: bytes) -> None:
        """Send raw bytes."""
        with self._lock:
            if self.sock:
                self.sock.sendall(data)
    
    def send_lsp(self, method: str, params: Optional[Dict] = None, 
                 req_id: Optional[int] = None) -> int:
        """Send LSP JSON-RPC request."""
        if req_id is None:
            req_id = self._next_id()
        
        msg = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            msg["params"] = params
        
        self.send_raw(self._encode(msg))
        return req_id
    
    def send_http_lsp(self, method: str, params: Optional[Dict] = None,
                      req_id: Optional[int] = None) -> int:
        """Send LSP request wrapped in HTTP POST."""
        if req_id is None:
            req_id = self._next_id()
        
        msg = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            msg["params"] = params
        
        body = json.dumps(msg, separators=(",", ":")).encode()
        hdrs = [
            "POST / HTTP/1.1",
            f"Host: {self.host}:{self.port}",
            "Content-Type: application/vscode-jsonrpc; charset=utf-8",
            f"Content-Length: {len(body)}",
        ]
        if self.csrf_token:
            hdrs.append(f"x-codeium-csrf-token: {self.csrf_token}")
        hdrs.append("Connection: keep-alive")
        
        if self.token:
            hdrs.append(f"Authorization: Bearer {self.token}")
        
        req = "\r\n".join(hdrs) + "\r\n\r\n"
        self.send_raw(req.encode() + body)
        return req_id
    
    def call(self, method: str, params: Optional[Dict] = None, 
             timeout: float = 8.0, use_http: bool = False) -> Optional[Dict]:
        """Make synchronous LSP call and wait for response."""
        req_id = self._next_id()
        ev = threading.Event()
        container: List[Dict] = []
        self._pending[req_id] = (ev, container)
        
        start = time.time()
        if use_http:
            self.send_http_lsp(method, params, req_id)
        else:
            self.send_lsp(method, params, req_id)
        
        ev.wait(timeout)
        self._pending.pop(req_id, None)
        
        elapsed = time.time() - start
        
        if container:
            self.health.success_count += 1
            self.health.last_used = time.time()
            # Update avg response time
            self.health.avg_response_time = (
                (self.health.avg_response_time * (self.health.success_count - 1) + elapsed)
                / self.health.success_count
            )
            return container[0]
        else:
            self.health.error_count += 1
            return None
    
    def notify(self, method: str, params: Optional[Dict] = None) -> None:
        """Send LSP notification (no response expected)."""
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        self.send_raw(self._encode(msg))
    
    def close(self) -> None:
        """Close connection."""
        self._running = False
        try:
            if self.sock:
                self.sock.close()
        except Exception:
            pass


class ConnectionPool:
    """Managed pool of LSP connections with health monitoring."""
    
    def __init__(self, min_connections: int = 5, max_connections: int = 20,
                 host: str = '127.0.0.1', port: Optional[int] = None,
                 token: Optional[str] = None, csrf_token: Optional[str] = None):
        self.min_connections = min_connections
        self.max_connections = max_connections
        self.host = host
        self.port = port
        self.token = token
        self.csrf_token = csrf_token
        
        self._connections: List[LSPConnection] = []
        self._health_status: Dict[str, ConnectionHealth] = {}
        self._lock = threading.Lock()
        self._round_robin_index = 0
        self._running = False
        self._health_check_thread: Optional[threading.Thread] = None
        
    def start(self) -> None:
        """Start the connection pool."""
        self._running = True
        
        # Create minimum connections
        for _ in range(self.min_connections):
            self._add_connection()
        
        # Start health check thread
        self._health_check_thread = threading.Thread(target=self._health_check_loop, daemon=True)
        self._health_check_thread.start()
    
    def stop(self) -> None:
        """Stop the connection pool and close all connections."""
        self._running = False
        
        with self._lock:
            for conn in self._connections:
                conn.close()
            self._connections.clear()
            self._health_status.clear()
    
    def _add_connection(self) -> Optional[LSPConnection]:
        """Add a new connection to the pool."""
        if self.port is None:
            return None
        
        try:
            conn = LSPConnection(
                port=self.port,
                host=self.host,
                token=self.token,
                csrf_token=self.csrf_token
            )
            if conn.connect():
                with self._lock:
                    self._connections.append(conn)
                    self._health_status[conn.conn_id] = conn.health
                return conn
        except Exception:
            pass
        return None
    
    def _remove_connection(self, conn: LSPConnection) -> None:
        """Remove a connection from the pool."""
        with self._lock:
            if conn in self._connections:
                self._connections.remove(conn)
                self._health_status.pop(conn.conn_id, None)
        conn.close()
    
    def _health_check_loop(self) -> None:
        """Background health check loop."""
        while self._running:
            time.sleep(30)  # Check every 30 seconds
            
            with self._lock:
                conns = list(self._connections)
            
            for conn in conns:
                # Check if connection is stale
                if conn.health.idle_seconds > 300:  # 5 minutes idle
                    # Send a heartbeat
                    try:
                        result = conn.call('$/alive', timeout=5.0)
                        if result is None:
                            conn.health.healthy = False
                    except Exception:
                        conn.health.healthy = False
                
                # Remove unhealthy connections
                if not conn.health.healthy or conn.health.error_count > 10:
                    self._remove_connection(conn)
            
            # Ensure minimum connections
            with self._lock:
                healthy_count = sum(1 for c in self._connections if c.health.healthy)
            
            while healthy_count < self.min_connections:
                if self._add_connection():
                    healthy_count += 1
                else:
                    break
    
    def get_connection(self, strategy: str = 'round_robin') -> Optional[LSPConnection]:
        """Get a connection using specified strategy."""
        with self._lock:
            healthy_conns = [c for c in self._connections if c.health.healthy]
            
            if not healthy_conns:
                # Try to add a connection
                self._lock.release()
                conn = self._add_connection()
                self._lock.acquire()
                return conn
            
            if strategy == 'round_robin':
                idx = self._round_robin_index % len(healthy_conns)
                self._round_robin_index = (self._round_robin_index + 1) % len(healthy_conns)
                return healthy_conns[idx]
            
            elif strategy == 'least_loaded':
                # Return connection with lowest avg response time
                return min(healthy_conns, key=lambda c: c.health.avg_response_time)
            
            elif strategy == 'random':
                import random
                return random.choice(healthy_conns)
            
            else:
                return healthy_conns[0]
    
    def get_stats(self) -> Dict[str, Any]:
        """Get pool statistics."""
        with self._lock:
            total = len(self._connections)
            healthy = sum(1 for c in self._connections if c.health.healthy)
            avg_response_time = (
                sum(c.health.avg_response_time for c in self._connections) / total
                if total > 0 else 0
            )
        
        return {
            'total_connections': total,
            'healthy_connections': healthy,
            'unhealthy_connections': total - healthy,
            'avg_response_time': avg_response_time,
            'min_connections': self.min_connections,
            'max_connections': self.max_connections,
        }
    
    def broadcast(self, method: str, params: Optional[Dict] = None) -> List[Optional[Dict]]:
        """Send same request to all healthy connections."""
        with self._lock:
            conns = [c for c in self._connections if c.health.healthy]
        
        results = []
        for conn in conns:
            try:
                result = conn.call(method, params, timeout=5.0)
                results.append(result)
            except Exception as e:
                results.append({'error': str(e)})
        
        return results

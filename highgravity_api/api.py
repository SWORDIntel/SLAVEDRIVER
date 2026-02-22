"""Main HIGHGRAVITY API - Unified interface for all capabilities."""

import json
import time
import socket
import struct
import sqlite3
import subprocess
import glob
import os
import signal
from typing import Dict, List, Optional, Any, Callable
from pathlib import Path

from .config import APIConfig, EvasionConfig, TelemetryConfig, MonitorConfig
from .connection import ConnectionPool, LSPConnection
from .routing import RoutingManager, RoutingProof
from .evasion import EvasionEngine, RequestContext
from .telemetry import TelemetrySystem, TelemetryEvent, EventType
from .monitor import LimitMonitor, LimitStatus


class HighGravityAPI:
    """
    Main API for external access to Antigravity capabilities.
    
    Provides unified interface for:
    - LSP/gRPC communication
    - Advanced evasion tactics
    - Connection pooling and load balancing
    - Real-time telemetry capture
    - Rate limit monitoring
    - Command routing proof
    
    Usage:
        # Auto-discover and connect
        api = HighGravityAPI(auto_discover=True)
        
        # Send LSP request with automatic evasion
        response = api.lsp_call('textDocument/completion', {...})
        
        # Get routing proof
        proof = api.router.get_routing_proof('textDocument/completion', {...})
        
        # Monitor limits
        status = api.limit_monitor.check()
        
        # Get telemetry stats
        stats = api.telemetry.get_stats()
    """
    
    def __init__(self, auto_discover: bool = False,
                 lsp_host: str = '127.0.0.1',
                 lsp_port: Optional[int] = None,
                 grpc_port: Optional[int] = None,
                 csrf_token: Optional[str] = None,
                 api_key: Optional[str] = None,
                 evasion_config: Optional[Dict] = None,
                 telemetry: bool = True,
                 limit_monitoring: bool = True):
        """
        Initialize HIGHGRAVITY API.
        
        Args:
            auto_discover: Automatically discover LS process and ports
            lsp_host: Host for LSP server (default: 127.0.0.1)
            lsp_port: LSP server port (auto-discovered if None)
            grpc_port: gRPC server port (auto-discovered if None)
            csrf_token: CSRF token for requests
            api_key: OAuth API key
            evasion_config: Evasion tactic configuration
            telemetry: Enable telemetry capture
            limit_monitoring: Enable limit monitoring
        """
        # Configuration
        self.config = APIConfig(
            auto_discover=auto_discover,
            lsp_host=lsp_host,
            lsp_port=lsp_port,
            grpc_port=grpc_port,
            csrf_token=csrf_token,
            api_key=api_key,
            evasion=EvasionConfig(**(evasion_config or {})),
            telemetry=TelemetryConfig(enabled=telemetry),
            monitoring=MonitorConfig(enabled=limit_monitoring),
        )
        
        # State
        self._ls_pid: Optional[int] = None
        self._state_db: Optional[Path] = None
        self._connected = False
        
        # Subsystems (initialized in connect())
        self.connection_pool: Optional[ConnectionPool] = None
        self.router: Optional[RoutingManager] = None
        self.evasion: Optional[EvasionEngine] = None
        self.telemetry: Optional[TelemetrySystem] = None
        self.limit_monitor: Optional[LimitMonitor] = None
        
        # Auto-discover if requested
        if auto_discover:
            self.discover()
    
    def discover(self) -> Dict[str, Any]:
        """
        Auto-discover Antigravity language server.
        
        Returns:
            Dictionary with discovered configuration
        """
        result = {
            'found': False,
            'pid': None,
            'lsp_port': None,
            'grpc_port': None,
            'csrf_token': None,
            'api_key': None,
        }
        
        # Discover LS process
        ls_info = self._discover_ls_process()
        if not ls_info:
            return result
        
        result['found'] = True
        result['pid'] = ls_info.get('pid')
        result['csrf_token'] = ls_info.get('csrf_token')
        self._ls_pid = ls_info.get('pid')
        self.config.csrf_token = ls_info.get('csrf_token')
        
        # Discover ports
        ports = self._discover_ls_ports(result['pid'])
        if len(ports) >= 1:
            result['lsp_port'] = ports[0]
            self.config.lsp_port = ports[0]
        if len(ports) >= 2:
            result['grpc_port'] = ports[1]
            self.config.grpc_port = ports[1]
        
        # Get API key from state DB
        self._state_db = self._find_state_db()
        token_info = self._get_current_token()
        if token_info:
            result['api_key'] = token_info.get('apiKey')
            result['email'] = token_info.get('email')
            self.config.api_key = token_info.get('apiKey')
        
        return result
    
    def _discover_ls_process(self) -> Optional[Dict]:
        """Discover running Antigravity language server."""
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
                    if a == "--csrf_token" and i + 1 < len(args):
                        cfg["csrf_token"] = args[i + 1]
                
                return cfg
            except Exception:
                continue
        
        return None
    
    def _discover_ls_ports(self, pid: int) -> List[int]:
        """Get listening ports for language server PID."""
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
                    addr = parts[3]
                    port = int(addr.rsplit(":", 1)[1])
                    if port > 1024:
                        ports.append(port)
                except (ValueError, IndexError):
                    continue
        except Exception:
            pass
        
        return sorted(ports)
    
    def _find_state_db(self) -> Optional[Path]:
        """Find Antigravity state database."""
        candidates = []
        
        for env_var in ("SUDO_USER", "USER", "LOGNAME"):
            user = os.environ.get(env_var)
            if user and user != "root":
                candidates.append(
                    Path(f"/home/{user}") / ".config" / "Antigravity" / "User" / 
                    "globalStorage" / "state.vscdb"
                )
        
        candidates.append(
            Path.home() / ".config" / "Antigravity" / "User" / 
            "globalStorage" / "state.vscdb"
        )
        
        for p in glob.glob("/home/*/.config/Antigravity/User/globalStorage/state.vscdb"):
            candidates.append(Path(p))
        
        for p in candidates:
            if p.exists():
                return p
        
        return None
    
    def _get_current_token(self) -> Optional[Dict]:
        """Extract current OAuth token from state database."""
        if not self._state_db or not self._state_db.exists():
            return None
        
        try:
            conn = sqlite3.connect(f"file:{self._state_db}?mode=ro", uri=True)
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
            }
        except Exception:
            return None
    
    def connect(self) -> bool:
        """
        Establish connections and initialize all subsystems.
        
        Returns:
            True if connection successful
        """
        try:
            # Ensure we have ports
            if not self.config.lsp_port:
                discovered = self.discover()
                if not discovered['found']:
                    raise ConnectionError("Could not discover language server")
            
            # Initialize connection pool
            self.connection_pool = ConnectionPool(
                min_connections=self.config.evasion.connection_pool_min,
                max_connections=self.config.evasion.connection_pool_max,
                host=self.config.lsp_host,
                port=self.config.lsp_port,
                token=self.config.api_key,
                csrf_token=self.config.csrf_token,
            )
            self.connection_pool.start()
            
            # Initialize routing manager
            self.router = RoutingManager(
                lsp_host=self.config.lsp_host,
                lsp_port=self.config.lsp_port,
                grpc_port=self.config.grpc_port,
                csrf_token=self.config.csrf_token,
                api_key=self.config.api_key,
            )
            
            # Initialize evasion engine
            self.evasion = EvasionEngine(self.config.evasion.to_dict())
            
            # Initialize telemetry
            if self.config.telemetry.enabled:
                self.telemetry = TelemetrySystem(self.config.telemetry.to_dict())
                self.telemetry.start()
                
                # Wire telemetry to router
                self.router.set_hop_callback(self._on_routing_hop)
            
            # Initialize limit monitor
            if self.config.monitoring.enabled:
                self.limit_monitor = LimitMonitor(self.config.monitoring.to_dict())
                self.limit_monitor.start(self._check_limits_impl)
            
            self._connected = True
            return True
            
        except Exception as e:
            self._connected = False
            raise ConnectionError(f"Failed to connect: {e}")
    
    def disconnect(self) -> None:
        """Clean shutdown of all subsystems."""
        self._connected = False
        
        if self.connection_pool:
            self.connection_pool.stop()
        
        if self.telemetry:
            self.telemetry.stop()
        
        if self.limit_monitor:
            self.limit_monitor.stop()
    
    def _on_routing_hop(self, hop) -> None:
        """Callback for routing hop telemetry."""
        if self.telemetry:
            event_type = EventType.LSP_HOP if 'lsp' in hop.hop_type else \
                        EventType.GRPC_HOP if 'grpc' in hop.hop_type else \
                        EventType.BACKEND_HOP
            
            self.telemetry.capture_event(
                event_type=event_type,
                latency_ms=hop.latency_ms,
                metadata=hop.details,
            )
    
    def _check_limits_impl(self) -> LimitStatus:
        """Internal limit check implementation."""
        status = LimitStatus()
        
        # Try to get actual limits via gRPC
        if self.config.grpc_port and self.config.api_key:
            try:
                grpc_status = self._grpc_call(
                    "LanguageServerService", "GetUserStatus", b""
                )
                
                # Parse status (simplified)
                if grpc_status and grpc_status.get('grpc-status') == '0':
                    status.tier = 'pro'  # Would parse from actual response
                    
            except Exception:
                pass
        
        # Fallback to defaults
        if status.total == 16384:  # Default
            # Assume free tier unless proven otherwise
            status.tier = 'free'
        
        return status
    
    def lsp_call(self, method: str, params: Optional[Dict] = None,
                 timeout: float = 30.0, apply_evasion: bool = True) -> Optional[Dict]:
        """
        Send LSP JSON-RPC request.
        
        Args:
            method: LSP method name
            params: Method parameters
            timeout: Request timeout
            apply_evasion: Apply evasion tactics
        
        Returns:
            Response dictionary or None on error
        """
        if not self._connected:
            raise RuntimeError("Not connected. Call connect() first.")
        
        start_time = time.time()
        context = None
        
        try:
            # Apply evasion
            if apply_evasion and self.evasion:
                method, params, context = self.evasion.prepare_request(method, params or {})
            
            # Get connection
            conn = self.connection_pool.get_connection()
            if not conn:
                raise ConnectionError("No healthy connections available")
            
            # Capture telemetry
            if self.telemetry:
                self.telemetry.capture_request(
                    method=method,
                    params=params,
                    connection_id=conn,
                    evasion_tactics=list(self.evasion._enabled.keys()) if self.evasion else [],
                )
            
            # Send request
            response = conn.call(method, params, timeout=timeout, use_http=True)
            
            # Calculate latency
            latency_ms = (time.time() - start_time) * 1000
            
            # Capture response telemetry
            if self.telemetry:
                self.telemetry.capture_response(
                    method=method,
                    response=response or {},
                    latency_ms=latency_ms,
                    connection_id=conn,
                )
            
            # Report to evasion engine
            if self.evasion and context:
                throttled = response is None or 'error' in str(response).lower()
                self.evasion.report_response(context, latency_ms, throttled)
            
            return response
            
        except Exception as e:
            if self.telemetry:
                self.telemetry.capture_error(method, str(e))
            raise
    
    def grpc_call(self, service: str, method: str, body: bytes = b"",
                  timeout: float = 30.0) -> Optional[Dict]:
        """
        Send gRPC request.
        
        Args:
            service: gRPC service name
            method: gRPC method name
            body: Request body
            timeout: Request timeout
        
        Returns:
            Response dictionary with gRPC status
        """
        return self._grpc_call(service, method, body, timeout)
    
    def _grpc_call(self, service: str, method: str, body: bytes,
                   timeout: float) -> Optional[Dict]:
        """Internal gRPC call implementation."""
        if not self.config.grpc_port:
            return None
        
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(timeout)
            s.connect((self.config.lsp_host, self.config.grpc_port))
            
            frame = struct.pack(">BI", 0, len(body)) + body
            req = (
                f"POST /exa.language_server_pb.{service}/{method} HTTP/1.1\r\n"
                f"Host: {self.config.lsp_host}:{self.config.grpc_port}\r\n"
                "Content-Type: application/grpc\r\n"
                f"Content-Length: {len(frame)}\r\n"
                "TE: trailers\r\n"
            )
            
            if self.config.csrf_token:
                req += f"x-codeium-csrf-token: {self.config.csrf_token}\r\n"
            if self.config.api_key:
                req += f"Authorization: Bearer {self.config.api_key}\r\n"
            
            req += "\r\n"
            
            s.sendall(req.encode() + frame)
            
            # Read response
            resp_data = b""
            start = time.time()
            while time.time() - start < timeout:
                chunk = s.recv(65536)
                if not chunk:
                    break
                resp_data += chunk
                if b"grpc-status" in resp_data.lower():
                    break
            
            s.close()
            
            # Parse gRPC status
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
            return {"grpc-status": "error", "grpc-message": str(e)}
    
    def send_completion(self, code: str, language: str = 'python',
                        position: Optional[Dict] = None) -> Optional[Dict]:
        """
        Send code completion request.
        
        Args:
            code: Source code
            language: Programming language
            position: Cursor position (default: end of code)
        
        Returns:
            Completion response
        """
        if position is None:
            lines = code.split('\n')
            position = {
                'line': len(lines) - 1,
                'character': len(lines[-1]) if lines else 0
            }
        
        # Create temporary file URI
        import tempfile
        with tempfile.NamedTemporaryFile(mode='w', suffix=f'.{language}', delete=False) as f:
            f.write(code)
            uri = f"file://{f.name}"
        
        params = {
            'textDocument': {'uri': uri, 'languageId': language},
            'position': position,
        }
        
        try:
            # Initialize first
            self.lsp_call('initialize', {
                'processId': os.getpid(),
                'clientInfo': {'name': 'highgravity_api'},
                'rootUri': None,
                'capabilities': {}
            })
            
            # Open document
            self.lsp_call('textDocument/didOpen', {
                'textDocument': {
                    'uri': uri,
                    'languageId': language,
                    'version': 1,
                    'text': code
                }
            })
            
            # Get completion
            return self.lsp_call('textDocument/completion', params)
            
        finally:
            # Cleanup temp file
            try:
                os.unlink(f.name)
            except Exception:
                pass
    
    def get_status(self) -> Dict[str, Any]:
        """Get comprehensive API status."""
        status = {
            'connected': self._connected,
            'config': self.config.to_dict(),
        }
        
        if self.connection_pool:
            status['connections'] = self.connection_pool.get_stats()
        
        if self.evasion:
            status['evasion'] = self.evasion.get_status()
        
        if self.telemetry:
            status['telemetry'] = self.telemetry.get_stats()
        
        if self.limit_monitor:
            status['limits'] = self.limit_monitor.get_stats()
        
        return status
    
    def get_routing_proof(self, method: str, params: Optional[Dict] = None) -> RoutingProof:
        """
        Get proof of command routing.
        
        Args:
            method: Method to trace
            params: Method parameters
        
        Returns:
            RoutingProof with full trace
        """
        if not self.router:
            raise RuntimeError("Router not initialized")
        
        return self.router.get_routing_proof(method, params)
    
    def __enter__(self):
        """Context manager entry."""
        self.connect()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.disconnect()
        return False

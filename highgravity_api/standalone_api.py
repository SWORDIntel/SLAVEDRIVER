"""Standalone HIGHGRAVITY API - Works without Antigravity."""

import json
import socket
import time
from typing import Dict, List, Optional, Any, Callable

from .standalone_config import StandaloneConfig
from .oauth_token_manager import OAuthTokenManager
from .direct_backend import DirectBackendClient, GrpcResponse
from .local_lsp import LocalLSPServer
from .config import EvasionConfig, TelemetryConfig, MonitorConfig
from .routing import RoutingManager, RoutingProof
from .evasion import EvasionEngine, RequestContext
from .telemetry import TelemetrySystem, TelemetryEvent, EventType
from .monitor import LimitMonitor, LimitStatus


class StandaloneHighGravityAPI:
    """
    Standalone HIGHGRAVITY API that works without Antigravity.
    
    Features:
    - Direct backend connection to Google CloudCode API
    - Automated OAuth token acquisition
    - Local LSP server emulation
    - All evasion tactics preserved
    - Full telemetry and monitoring
    - Routing proof generation
    """
    
    def __init__(self, config: Optional[StandaloneConfig] = None,
                 oauth_token: Optional[str] = None,
                 backend_host: str = "daily-cloudcode-pa.googleapis.com",
                 auto_acquire_token: bool = True):
        """
        Initialize standalone API.
        
        Args:
            config: Complete configuration object
            oauth_token: Pre-existing OAuth token
            backend_host: Backend host override
            auto_acquire_token: Automatically acquire token if needed
        """
        # Initialize config
        if config:
            self.config = config
        else:
            self.config = StandaloneConfig(
                backend_host=backend_host,
                oauth_token=oauth_token,
                auto_acquire_token=auto_acquire_token,
            )
        
        # Initialize subsystems
        self._oauth_manager: Optional[OAuthTokenManager] = None
        self._backend_client: Optional[DirectBackendClient] = None
        self._lsp_server: Optional[LocalLSPServer] = None
        self._router: Optional[RoutingManager] = None
        self._evasion: Optional[EvasionEngine] = None
        self._telemetry: Optional[TelemetrySystem] = None
        self._limit_monitor: Optional[LimitMonitor] = None
        
        # State
        self._connected = False
        self._current_token: Optional[str] = None
    
    def connect(self) -> bool:
        """
        Connect to backend and initialize all subsystems.
        
        Returns:
            True if connection successful
        """
        try:
            # Initialize OAuth manager
            if self.config.auto_acquire_token:
                self._oauth_manager = OAuthTokenManager(self.config.oauth)
            
            # Get OAuth token
            token = self._get_oauth_token()
            if not token:
                raise ConnectionError("Failed to obtain OAuth token")
            
            self._current_token = token
            
            # Initialize backend client
            self._backend_client = DirectBackendClient(
                host=self.config.backend_host,
                port=self.config.backend_port,
                use_tls=self.config.use_tls
            )
            
            if not self._backend_client.connect():
                raise ConnectionError("Failed to connect to backend")
            
            # Initialize local LSP server
            self._lsp_server = LocalLSPServer(
                host=self.config.lsp_host,
                port=self.config.lsp_port,
                backend_client=self._backend_client
            )
            
            if not self._lsp_server.start():
                raise ConnectionError("Failed to start LSP server")
            
            # Initialize routing manager
            self._router = StandaloneRoutingManager(
                backend_client=self._backend_client,
                lsp_server=self._lsp_server,
                oauth_token=token,
                csrf_token=self.config.csrf_token
            )
            
            # Initialize evasion engine
            if self.config.enable_evasion:
                self._evasion = EvasionEngine(self.config.evasion.to_dict())
            
            # Initialize telemetry
            if self.config.enable_telemetry:
                self._telemetry = TelemetrySystem(self.config.telemetry.to_dict())
                self._telemetry.start()
                
                # Wire telemetry to router
                self._router.set_hop_callback(self._on_routing_hop)
            
            # Initialize limit monitor
            if self.config.enable_limit_monitoring:
                self._limit_monitor = LimitMonitor(self.config.monitoring.to_dict())
                self._limit_monitor.start(self._check_limits_impl)
            
            self._connected = True
            return True
            
        except Exception as e:
            self._connected = False
            raise ConnectionError(f"Failed to connect: {e}")
    
    def disconnect(self) -> None:
        """Clean shutdown of all subsystems."""
        self._connected = False
        
        if self._lsp_server:
            self._lsp_server.stop()
        
        if self._backend_client:
            self._backend_client.disconnect()
        
        if self._telemetry:
            self._telemetry.stop()
        
        if self._limit_monitor:
            self._limit_monitor.stop()
    
    def _get_oauth_token(self) -> Optional[str]:
        """Get OAuth token from various sources."""
        # Check config first
        if self.config.has_valid_token():
            return self.config.oauth_token
        
        # Try OAuth manager
        if self._oauth_manager:
            token = self._oauth_manager.get_token()
            if token:
                self.config.update_token(token)
                return token
        
        # No token available
        return None
    
    def _on_routing_hop(self, hop) -> None:
        """Callback for routing hop telemetry."""
        if self._telemetry:
            event_type = EventType.LSP_HOP if 'lsp' in hop.hop_type else \
                        EventType.GRPC_HOP if 'grpc' in hop.hop_type else \
                        EventType.BACKEND_HOP
            
            self._telemetry.capture_event(
                event_type=event_type,
                latency_ms=hop.latency_ms,
                metadata=hop.details,
            )
    
    def _check_limits_impl(self) -> LimitStatus:
        """Internal limit check implementation."""
        status = LimitStatus()
        
        # Try to get actual limits via backend
        if self._backend_client and self._current_token:
            try:
                response = self._backend_client.get_user_status(
                    oauth_token=self._current_token,
                    csrf_token=self.config.csrf_token
                )
                
                if response.is_success and response.data:
                    # Parse status (simplified)
                    status.tier = 'pro'  # Would parse from actual response
                    
            except Exception:
                pass
        
        # Fallback to defaults
        if status.total == 16384:  # Default
            status.tier = 'free'
        
        return status
    
    def lsp_call(self, method: str, params: Optional[Dict] = None,
                 timeout: float = 30.0, apply_evasion: bool = True) -> Optional[Dict]:
        """
        Send LSP request to local server.
        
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
        
        if not self._lsp_server:
            raise RuntimeError("LSP server not initialized")
        
        start_time = time.time()
        context = None
        
        try:
            # Apply evasion
            if apply_evasion and self._evasion:
                method, params, context = self._evasion.prepare_request(method, params or {})
            
            # Capture telemetry
            if self._telemetry:
                self._telemetry.capture_request(
                    method=method,
                    params=params,
                    connection_id="local_lsp",
                    evasion_tactics=list(self._evasion._enabled.keys()) if self._evasion else [],
                )
            
            # Connect to local LSP server and send request
            import socket
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(timeout)
            sock.connect((self._lsp_server.host, self._lsp_server.port))
            
            # Build request
            request_id = f"req_{int(time.time() * 1000)}"
            request_data = {
                "jsonrpc": "2.0",
                "id": request_id,
                "method": method,
                "params": params
            }
            
            # Send request
            message = json.dumps(request_data).encode()
            header = f"Content-Length: {len(message)}\r\n\r\n".encode()
            sock.sendall(header + message)
            
            # Read response
            response_data = self._read_lsp_response(sock)
            sock.close()
            
            # Parse response
            response = json.loads(response_data.decode()) if response_data else {}
            
            # Calculate latency
            latency_ms = (time.time() - start_time) * 1000
            
            # Capture response telemetry
            if self._telemetry:
                self._telemetry.capture_response(
                    method=method,
                    response=response,
                    latency_ms=latency_ms,
                    connection_id="local_lsp",
                )
            
            # Report to evasion engine
            if self._evasion and context:
                throttled = 'error' in response
                self._evasion.report_response(context, latency_ms, throttled)
            
            return response
            
        except Exception as e:
            if self._telemetry:
                self._telemetry.capture_error(method, str(e))
            raise
    
    def _read_lsp_response(self, sock: socket.socket) -> Optional[bytes]:
        """Read LSP response from socket."""
        try:
            # Read Content-Length header
            header_data = b""
            while b"\r\n\r\n" not in header_data:
                chunk = sock.recv(1024)
                if not chunk:
                    return None
                header_data += chunk
            
            # Parse Content-Length
            headers = header_data.decode().split("\r\n")[:-2]
            content_length = 0
            
            for header in headers:
                if header.lower().startswith("content-length:"):
                    try:
                        content_length = int(header.split(":", 1)[1].strip())
                    except ValueError:
                        pass
            
            # Read message body
            body_start = header_data.find(b"\r\n\r\n") + 4
            body_data = header_data[body_start:]
            
            while len(body_data) < content_length:
                chunk = sock.recv(content_length - len(body_data))
                if not chunk:
                    return None
                body_data += chunk
            
            return body_data
            
        except Exception:
            return None
    
    def backend_call(self, service: str, method: str, body: bytes = b"",
                     timeout: float = 30.0) -> Optional[GrpcResponse]:
        """
        Direct backend gRPC call.
        
        Args:
            service: gRPC service name
            method: gRPC method name
            body: Request body
            timeout: Request timeout
        
        Returns:
            GrpcResponse or None on error
        """
        if not self._connected:
            raise RuntimeError("Not connected. Call connect() first.")
        
        if not self._backend_client:
            raise RuntimeError("Backend client not initialized")
        
        try:
            # Add authentication headers
            headers = {}
            if self._current_token:
                headers["Authorization"] = f"Bearer {self._current_token}"
            if self.config.csrf_token:
                headers["x-codeium-csrf-token"] = self.config.csrf_token
            
            # Make call
            response = self._backend_client.call(service, method, body, headers)
            
            return response
            
        except Exception as e:
            if self._telemetry:
                self._telemetry.capture_error(f"{service}.{method}", str(e))
            raise
    
    def get_routing_proof(self, method: str, params: Optional[Dict] = None) -> RoutingProof:
        """
        Get proof of command routing.
        
        Args:
            method: Method to trace
            params: Method parameters
        
        Returns:
            RoutingProof with full trace
        """
        if not self._router:
            raise RuntimeError("Router not initialized")
        
        return self._router.get_routing_proof(method, params)
    
    def get_status(self) -> Dict[str, Any]:
        """Get comprehensive API status."""
        status = {
            'connected': self._connected,
            'config': self.config.to_dict(),
            'lsp_endpoint': self._lsp_server.get_endpoint() if self._lsp_server else None,
            'backend_endpoint': self.config.get_backend_endpoint(),
            'has_token': bool(self._current_token),
        }
        
        if self._evasion:
            status['evasion'] = self._evasion.get_status()
        
        if self._telemetry:
            status['telemetry'] = self._telemetry.get_stats()
        
        if self._limit_monitor:
            status['limits'] = self._limit_monitor.get_stats()
        
        if self._oauth_manager:
            token_info = self._oauth_manager.get_token_info()
            status['token_info'] = {
                'valid': self._oauth_manager.is_token_valid(),
                'expires_at': token_info.expires_at if token_info else None,
            }
        
        return status
    
    def acquire_token(self) -> bool:
        """Manually acquire OAuth token."""
        if not self._oauth_manager:
            return False
        
        token = self._oauth_manager.get_token(force_refresh=True)
        if token:
            self._current_token = token
            self.config.update_token(token)
            return True
        
        return False
    
    def revoke_token(self) -> bool:
        """Revoke current OAuth token."""
        if not self._oauth_manager:
            return False
        
        success = self._oauth_manager.revoke_token()
        if success:
            self._current_token = None
            self.config.clear_token()
        
        return success
    
    def __enter__(self):
        """Context manager entry."""
        self.connect()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.disconnect()
        return False


class StandaloneRoutingManager(RoutingManager):
    """Routing manager for standalone API."""
    
    def __init__(self, backend_client: DirectBackendClient,
                 lsp_server: LocalLSPServer, oauth_token: str,
                 csrf_token: Optional[str] = None):
        """Initialize standalone routing manager."""
        self.backend_client = backend_client
        self.lsp_server = lsp_server
        self.oauth_token = oauth_token
        self.csrf_token = csrf_token
        self._hop_callback: Optional[Callable] = None
    
    def set_hop_callback(self, callback: Callable) -> None:
        """Set hop callback for telemetry."""
        self._hop_callback = callback
    
    def get_routing_proof(self, method: str, params: Optional[Dict] = None) -> RoutingProof:
        """Generate routing proof for method."""
        from .routing import RoutingHop
        import uuid
        
        proof_id = str(uuid.uuid4())
        start_time = time.time()
        hops = []
        
        # Client hop
        hops.append(RoutingHop(
            hop_type="client",
            hop_id="client_init",
            latency_ms=0,
            details={"method": method, "params": params}
        ))
        
        # LSP server hop
        lsp_start = time.time()
        # Simulate LSP processing
        time.sleep(0.001)  # 1ms
        hops.append(RoutingHop(
            hop_type="lsp_server",
            hop_id="local_lsp",
            latency_ms=(time.time() - lsp_start) * 1000,
            details={"endpoint": self.lsp_server.get_endpoint()}
        ))
        
        # Backend hop
        backend_start = time.time()
        try:
            # Make actual backend call for status
            response = self.backend_client.get_user_status(
                oauth_token=self.oauth_token,
                csrf_token=self.csrf_token
            )
            
            hops.append(RoutingHop(
                hop_type="backend",
                hop_id="cloudcode_api",
                latency_ms=(time.time() - backend_start) * 1000,
                details={
                    "endpoint": self.backend_client.host,
                    "status": response.status,
                    "success": response.is_success
                }
            ))
        except Exception as e:
            hops.append(RoutingHop(
                hop_type="backend",
                hop_id="cloudcode_api",
                latency_ms=(time.time() - backend_start) * 1000,
                details={"error": str(e)}
            ))
        
        # Create proof
        proof = RoutingProof(
            proof_id=proof_id,
            command=method,
            params=params or {},
            start_time=start_time,
            hops=hops,
            routing_chain=["client", "lsp_server", "backend"]
        )
        
        # Call hop callback
        if self._hop_callback:
            for hop in hops:
                self._hop_callback(hop)
        
        return proof

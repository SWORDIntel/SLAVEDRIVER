"""Enhanced Standalone API with custom URL handler support."""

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
from .custom_url_handler import PerWindowOAuthManager, CustomURLHandler


class EnhancedStandaloneHighGravityAPI:
    """Enhanced Standalone API with per-window URL handler support."""
    
    def __init__(
        self,
        config: Optional[StandaloneConfig] = None,
        window_id: Optional[str] = None,
        enable_per_window_auth: bool = True
    ):
        """Initialize enhanced standalone API.
        
        Args:
            config: Standalone configuration
            window_id: Window identifier for per-window auth
            enable_per_window_auth: Enable per-window OAuth handling
        """
        self.config = config or StandaloneConfig()
        self.window_id = window_id or f"api_instance_{int(time.time())}"
        self.enable_per_window_auth = enable_per_window_auth
        
        # Core components
        self._oauth_manager = OAuthTokenManager(self.config.oauth)
        self._backend_client = DirectBackendClient(
            host=self.config.backend_host,
            port=self.config.backend_port,
            use_tls=self.config.use_tls
        )
        self._lsp_server = LocalLSPServer(
            host=self.config.lsp_host,
            port=self.config.lsp_port
        )
        
        # Enhanced components
        if enable_per_window_auth:
            self._per_window_oauth = PerWindowOAuthManager(self.config.oauth)
            self._url_handler = self._per_window_oauth.url_handler
        else:
            self._per_window_oauth = None
            self._url_handler = None
        
        # Standard components
        self._router = None
        self._evasion = None
        self._telemetry = None
        self._limit_monitor = None
        
        # Connection state
        self._connected = False
        self._current_token = None
    
    def register_window_auth(
        self,
        window_id: str,
        window_title: Optional[str] = None,
        custom_callback_url: Optional[str] = None
    ) -> str:
        """Register a window for OAuth authentication.
        
        Args:
            window_id: Unique window identifier
            window_title: Optional window title
            custom_callback_url: Optional custom callback URL
            
        Returns:
            Handler ID for the registered window
        """
        if not self.enable_per_window_auth:
            raise ValueError("Per-window auth is not enabled")
        
        handler_id = self._per_window_oauth.register_window(
            window_id=window_id,
            window_title=window_title,
            custom_callback_url=custom_callback_url
        )
        
        return handler_id
    
    def unregister_window_auth(self, window_id: str) -> bool:
        """Unregister a window from OAuth authentication.
        
        Args:
            window_id: Window ID to unregister
            
        Returns:
            True if window was found and unregistered
        """
        if not self.enable_per_window_auth:
            return False
        
        return self._per_window_oauth.unregister_window(window_id)
    
    def launch_auth_for_window(
        self,
        window_id: str,
        scopes: Optional[List[str]] = None
    ) -> bool:
        """Launch OAuth flow for a specific window.
        
        Args:
            window_id: Window ID to launch auth for
            scopes: Optional OAuth scopes
            
        Returns:
            True if auth launch was successful
        """
        if not self.enable_per_window_auth:
            return False
        
        return self._per_window_oauth.launch_auth_for_window(window_id, scopes)
    
    def get_window_token(self, window_id: str):
        """Get OAuth token for a specific window.
        
        Args:
            window_id: Window ID to get token for
            
        Returns:
            TokenInfo or None if not found
        """
        if not self.enable_per_window_auth:
            return self._current_token
        
        return self._per_window_oauth.get_window_token(window_id)
    
    def set_window_token(self, window_id: str, token):
        """Set OAuth token for a specific window.
        
        Args:
            window_id: Window ID to set token for
            token: TokenInfo to set
        """
        if not self.enable_per_window_auth:
            self._current_token = token
            return
        
        self._per_window_oauth.set_window_token(window_id, token)
    
    def refresh_window_token(self, window_id: str) -> bool:
        """Refresh OAuth token for a specific window.
        
        Args:
            window_id: Window ID to refresh token for
            
        Returns:
            True if refresh was successful
        """
        if not self.enable_per_window_auth:
            return self._oauth_manager.refresh_token()
        
        return self._per_window_oauth.refresh_window_token(window_id)
    
    def connect(self, window_id: Optional[str] = None) -> bool:
        """Connect to backend services.
        
        Args:
            window_id: Optional window ID to use for authentication
            
        Returns:
            True if connection was successful
        """
        try:
            # Get token for specified window or default
            target_window_id = window_id or self.window_id
            
            if self.enable_per_window_auth:
                token = self._per_window_oauth.get_window_token(target_window_id)
                if not token:
                    # Try to launch auth for the window
                    if self._per_window_oauth.launch_auth_for_window(target_window_id):
                        print(f"🔐 Launched OAuth flow for window: {target_window_id}")
                        print("   Please complete authentication in your browser...")
                        
                        # Wait for token (with timeout)
                        timeout = 300  # 5 minutes
                        start_time = time.time()
                        
                        while time.time() - start_time < timeout:
                            token = self._per_window_oauth.get_window_token(target_window_id)
                            if token:
                                break
                            time.sleep(2)
                        
                        if not token:
                            raise ConnectionError("Authentication timeout")
                    else:
                        raise ConnectionError("Failed to launch OAuth flow")
                
                self._current_token = token.access_token
            else:
                # Use standard OAuth manager
                token = self._oauth_manager.get_token()
                if not token:
                    raise ConnectionError("Failed to obtain OAuth token")
                self._current_token = token
            
            # Connect to backend
            if not self._backend_client.connect():
                raise ConnectionError("Failed to connect to backend")
            
            # Start LSP server
            if not self._lsp_server.start(block=False):
                raise ConnectionError("Failed to start LSP server")
            
            # Initialize components
            self._initialize_components()
            
            self._connected = True
            return True
            
        except Exception as e:
            print(f"Connection failed: {e}")
            return False
    
    def disconnect(self):
        """Disconnect from all services."""
        if self._lsp_server:
            self._lsp_server.stop()
        
        if self._backend_client:
            self._backend_client.disconnect()
        
        if self._telemetry:
            self._telemetry.stop()
        
        if self._limit_monitor:
            self._limit_monitor.stop()
        
        self._connected = False
    
    def _initialize_components(self):
        """Initialize API components."""
        # Initialize evasion engine
        if self.config.enable_evasion:
            self._evasion = EvasionEngine(self.config.evasion.to_dict())
        
        # Initialize telemetry
        if self.config.enable_telemetry:
            self._telemetry = TelemetrySystem(self.config.telemetry.to_dict())
            self._telemetry.start()
        
        # Initialize limit monitor
        if self.config.enable_limit_monitoring:
            self._limit_monitor = LimitMonitor(self.config.monitoring.to_dict())
            self._limit_monitor.start()
        
        # Initialize routing manager
        self._router = StandaloneRoutingManager(
            backend_client=self._backend_client,
            lsp_server=self._lsp_server,
            oauth_token=self._current_token,
            csrf_token=self.config.csrf_token
        )
    
    def get_auth_status(self) -> Dict[str, Any]:
        """Get authentication status for all windows.
        
        Returns:
            Authentication status dictionary
        """
        status = {
            'per_window_auth_enabled': self.enable_per_window_auth,
            'current_window': self.window_id,
            'has_token': self._current_token is not None
        }
        
        if self.enable_per_window_auth:
            oauth_status = self._per_window_oauth.get_status()
            status.update({
                'active_windows': oauth_status['active_windows'],
                'handler_count': oauth_status['token_count'],
                'handlers': oauth_status['handlers']
            })
        
        return status
    
    def list_registered_windows(self) -> List[Dict[str, Any]]:
        """List all registered windows with their status.
        
        Returns:
            List of window information dictionaries
        """
        if not self.enable_per_window_auth:
            return []
        
        windows = []
        handlers = self._url_handler.list_active_handlers()
        
        for handler_id, handler_data in handlers.items():
            window_id = handler_data['window_id']
            token = self._per_window_oauth.get_window_token(window_id)
            
            windows.append({
                'window_id': window_id,
                'handler_id': handler_id,
                'window_title': handler_data.get('window_title'),
                'callback_url': handler_data.get('callback_url'),
                'has_token': token is not None,
                'token_expires_in': token.expires_in if token else None,
                'created_at': handler_data.get('created_at'),
                'active': handler_data.get('active', False)
            })
        
        return windows
    
    def cleanup_expired_handlers(self) -> int:
        """Clean up expired URL handlers.
        
        Returns:
            Number of handlers cleaned up
        """
        if not self.enable_per_window_auth:
            return 0
        
        return self._url_handler.cleanup_expired_handlers()
    
    def __enter__(self):
        """Context manager entry."""
        self.connect()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.disconnect()


class StandaloneRoutingManager:
    """Routing manager for standalone API."""
    
    def __init__(
        self,
        backend_client: DirectBackendClient,
        lsp_server: LocalLSPServer,
        oauth_token: str,
        csrf_token: Optional[str] = None
    ):
        self.backend_client = backend_client
        self.lsp_server = lsp_server
        self.oauth_token = oauth_token
        self.csrf_token = csrf_token
    
    def get_routing_proof(self, command: str, params: Dict[str, Any]) -> RoutingProof:
        """Generate routing proof for a command."""
        # Implementation would be similar to original routing manager
        # but adapted for standalone backend
        pass

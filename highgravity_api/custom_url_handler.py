"""Custom URL handler for OAuth tokens - per-window registration."""

import webbrowser
import threading
import time
import uuid
from typing import Dict, Optional, Callable, Any
from urllib.parse import urlparse, parse_qs
import json
import os

from .oauth_token_manager import OAuthTokenManager, TokenInfo
from .secure_config import get_config_manager


class CustomURLHandler:
    """Custom URL handler for OAuth tokens with per-window registration."""
    
    def __init__(self):
        self._handlers: Dict[str, Dict[str, Any]] = {}
        self._default_handler: Optional[str] = None
        self._lock = threading.Lock()
    
    def register_handler(
        self,
        window_id: str,
        callback_url: str,
        token_callback: Callable[[str, Dict[str, Any]], None],
        window_title: Optional[str] = None,
        auto_close: bool = True,
        timeout: int = 300
    ) -> str:
        """Register a URL handler for a specific window.
        
        Args:
            window_id: Unique identifier for the window
            callback_url: URL to handle OAuth callbacks
            token_callback: Function to call when token is received
            window_title: Optional window title for display
            auto_close: Whether to auto-close callback window
            timeout: Timeout in seconds for callback
            
        Returns:
            Handler ID
        """
        handler_id = str(uuid.uuid4())
        
        with self._lock:
            self._handlers[handler_id] = {
                'window_id': window_id,
                'callback_url': callback_url,
                'token_callback': token_callback,
                'window_title': window_title or f"OAuth Auth - {window_id}",
                'auto_close': auto_close,
                'timeout': timeout,
                'created_at': time.time(),
                'active': True
            }
        
        return handler_id
    
    def unregister_handler(self, handler_id: str) -> bool:
        """Unregister a URL handler.
        
        Args:
            handler_id: Handler ID to unregister
            
        Returns:
            True if handler was found and removed
        """
        with self._lock:
            if handler_id in self._handlers:
                del self._handlers[handler_id]
                if self._default_handler == handler_id:
                    self._default_handler = None
                return True
        return False
    
    def set_default_handler(self, handler_id: str) -> bool:
        """Set default handler for when no specific window match.
        
        Args:
            handler_id: Handler ID to set as default
            
        Returns:
            True if handler exists and was set as default
        """
        with self._lock:
            if handler_id in self._handlers:
                self._default_handler = handler_id
                return True
        return False
    
    def get_handler_for_window(self, window_id: str) -> Optional[str]:
        """Get handler ID for a specific window.
        
        Args:
            window_id: Window ID to find handler for
            
        Returns:
            Handler ID or None if not found
        """
        with self._lock:
            for handler_id, handler_data in self._handlers.items():
                if (handler_data['window_id'] == window_id and 
                    handler_data['active']):
                    return handler_id
        
        # Return default handler if no specific match
        return self._default_handler
    
    def launch_oauth_flow(
        self,
        handler_id: str,
        auth_url: str,
        state: Optional[str] = None
    ) -> bool:
        """Launch OAuth flow for a specific handler.
        
        Args:
            handler_id: Handler ID to use
            auth_url: OAuth authorization URL
            state: Optional state parameter
            
        Returns:
            True if launch was successful
        """
        with self._lock:
            if handler_id not in self._handlers:
                return False
            
            handler = self._handlers[handler_id]
            
            # Add state parameter if not present
            if state and 'state=' not in auth_url:
                separator = '&' if '?' in auth_url else '?'
                auth_url += f"{separator}state={state}"
            
            # Store state for verification
            handler['expected_state'] = state
            
            # Launch browser
            try:
                webbrowser.open(auth_url)
                handler['launched_at'] = time.time()
                return True
            except Exception:
                return False
    
    def handle_callback(self, callback_url: str) -> bool:
        """Handle OAuth callback URL.
        
        Args:
            callback_url: Full callback URL with auth code
            
        Returns:
            True if callback was handled successfully
        """
        try:
            parsed = urlparse(callback_url)
            query_params = parse_qs(parsed.query)
            
            # Extract authorization code and state
            if 'code' not in query_params:
                return False
            
            auth_code = query_params['code'][0]
            state = query_params.get('state', [None])[0]
            
            # Find matching handler
            handler_id = None
            
            # Try to match by state first
            if state:
                with self._lock:
                    for hid, handler in self._handlers.items():
                        if (handler.get('expected_state') == state and 
                            handler['active']):
                            handler_id = hid
                            break
            
            # If no state match, try to find default handler
            if not handler_id:
                handler_id = self._default_handler
            
            if not handler_id:
                return False
            
            with self._lock:
                if handler_id not in self._handlers:
                    return False
                
                handler = self._handlers[handler_id]
                
                # Verify state if expected
                if handler.get('expected_state') and state != handler.get('expected_state'):
                    return False
                
                # Call token callback
                try:
                    handler['token_callback'](auth_code, query_params)
                    handler['last_callback'] = time.time()
                    return True
                except Exception:
                    return False
        
        except Exception:
            return False
    
    def cleanup_expired_handlers(self) -> int:
        """Clean up expired handlers.
        
        Returns:
            Number of handlers cleaned up
        """
        current_time = time.time()
        expired_handlers = []
        
        with self._lock:
            for handler_id, handler in self._handlers.items():
                # Check timeout (30 minutes default)
                timeout = handler.get('timeout', 1800)
                if current_time - handler.get('created_at', 0) > timeout:
                    expired_handlers.append(handler_id)
            
            for handler_id in expired_handlers:
                del self._handlers[handler_id]
                if self._default_handler == handler_id:
                    self._default_handler = None
        
        return len(expired_handlers)
    
    def get_handler_status(self, handler_id: str) -> Optional[Dict[str, Any]]:
        """Get status of a specific handler.
        
        Args:
            handler_id: Handler ID to get status for
            
        Returns:
            Handler status dict or None if not found
        """
        with self._lock:
            if handler_id not in self._handlers:
                return None
            
            handler = self._handlers[handler_id].copy()
            # Remove callback function as it's not serializable
            handler.pop('token_callback', None)
            return handler
    
    def list_active_handlers(self) -> Dict[str, Dict[str, Any]]:
        """List all active handlers.
        
        Returns:
            Dict of handler_id -> handler_status
        """
        with self._lock:
            result = {}
            for handler_id, handler in self._handlers.items():
                if handler['active']:
                    status = handler.copy()
                    status.pop('token_callback', None)
                    result[handler_id] = status
            return result


class PerWindowOAuthManager:
    """OAuth manager with per-window URL handler registration."""
    
    def __init__(self, oauth_config=None):
        # Use secure config if no oauth_config provided
        if oauth_config is None:
            config_manager = get_config_manager()
            oauth_config = config_manager.config.oauth
        
        self.oauth_config = oauth_config
        self.token_manager = OAuthTokenManager(oauth_config)
        self.url_handler = CustomURLHandler()
        self._window_tokens: Dict[str, TokenInfo] = {}
    
    def register_window(
        self,
        window_id: str,
        window_title: Optional[str] = None,
        custom_callback_url: Optional[str] = None
    ) -> str:
        """Register a window for OAuth handling.
        
        Args:
            window_id: Unique window identifier
            window_title: Optional window title
            custom_callback_url: Optional custom callback URL
            
        Returns:
            Handler ID
        """
        # Generate callback URL
        if not custom_callback_url:
            port = self._get_available_port()
            custom_callback_url = f"http://localhost:{port}/callback"
        
        # Create token callback
        def token_callback(auth_code: str, query_params: Dict[str, Any]):
            self._handle_token_callback(window_id, auth_code, query_params)
        
        # Register handler
        handler_id = self.url_handler.register_handler(
            window_id=window_id,
            callback_url=custom_callback_url,
            token_callback=token_callback,
            window_title=window_title,
            auto_close=True,
            timeout=300
        )
        
        return handler_id
    
    def unregister_window(self, window_id: str) -> bool:
        """Unregister a window.
        
        Args:
            window_id: Window ID to unregister
            
        Returns:
            True if window was found and unregistered
        """
        # Find and remove handler
        handler_id = self.url_handler.get_handler_for_window(window_id)
        if handler_id:
            self.url_handler.unregister_handler(handler_id)
        
        # Remove stored token
        if window_id in self._window_tokens:
            del self._window_tokens[window_id]
        
        return True
    
    def launch_auth_for_window(
        self,
        window_id: str,
        scopes: Optional[list] = None
    ) -> bool:
        """Launch OAuth flow for a specific window.
        
        Args:
            window_id: Window ID to launch auth for
            scopes: Optional OAuth scopes (uses config defaults if not provided)
            
        Returns:
            True if launch was successful
        """
        handler_id = self.url_handler.get_handler_for_window(window_id)
        if not handler_id:
            return False
        
        # Use config scopes if none provided
        if scopes is None:
            scopes = self.oauth_config.scopes
        
        # Build auth URL
        auth_url = self._build_auth_url(scopes)
        
        # Generate state
        state = f"{window_id}_{int(time.time())}"
        
        return self.url_handler.launch_oauth_flow(handler_id, auth_url, state)
    
    def get_window_token(self, window_id: str) -> Optional[TokenInfo]:
        """Get token for a specific window.
        
        Args:
            window_id: Window ID to get token for
            
        Returns:
            TokenInfo or None if not found
        """
        return self._window_tokens.get(window_id)
    
    def set_window_token(self, window_id: str, token: TokenInfo):
        """Set token for a specific window.
        
        Args:
            window_id: Window ID to set token for
            token: Token to set
        """
        self._window_tokens[window_id] = token
    
    def refresh_window_token(self, window_id: str) -> bool:
        """Refresh token for a specific window.
        
        Args:
            window_id: Window ID to refresh token for
            
        Returns:
            True if refresh was successful
        """
        token = self._window_tokens.get(window_id)
        if not token or not token.refresh_token:
            return False
        
        # Use token manager to refresh
        if self.token_manager._refresh_token():
            # Update window token
            new_token = self.token_manager._current_token
            if new_token:
                self._window_tokens[window_id] = new_token
                return True
        
        return False
    
    def _handle_token_callback(
        self,
        window_id: str,
        auth_code: str,
        query_params: Dict[str, Any]
    ):
        """Handle OAuth token callback for a window."""
        try:
            # Exchange code for token
            if self.token_manager._exchange_code_for_token(auth_code):
                token = self.token_manager._current_token
                if token:
                    # Store token for window
                    self._window_tokens[window_id] = token
                    print(f"✓ Token acquired for window: {window_id}")
                else:
                    print(f"✗ Failed to acquire token for window: {window_id}")
            else:
                print(f"✗ Failed to exchange code for token: {window_id}")
        
        except Exception as e:
            print(f"✗ Error handling token callback for {window_id}: {e}")
    
    def _build_auth_url(self, scopes: list) -> str:
        """Build OAuth authorization URL."""
        base_url = self.oauth_config.auth_uri
        
        params = {
            'client_id': self.oauth_config.client_id,
            'redirect_uri': self.oauth_config.redirect_uri,
            'scope': ' '.join(scopes),
            'response_type': 'code',
            'access_type': 'offline',
            'prompt': 'consent'
        }
        
        query_string = '&'.join([f"{k}={v}" for k, v in params.items()])
        return f"{base_url}?{query_string}"
    
    def _get_available_port(self) -> int:
        """Get an available port for callback server."""
        import socket
        
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(('', 0))
            s.listen(1)
            port = s.getsockname()[1]
        
        return port
    
    def get_status(self) -> Dict[str, Any]:
        """Get overall status."""
        return {
            'active_windows': list(self._window_tokens.keys()),
            'handlers': self.url_handler.list_active_handlers(),
            'token_count': len(self._window_tokens)
        }


# Global instance
_global_url_handler = None


def get_global_url_handler() -> CustomURLHandler:
    """Get global URL handler instance."""
    global _global_url_handler
    if _global_url_handler is None:
        _global_url_handler = CustomURLHandler()
    return _global_url_handler


def register_global_handler(
    window_id: str,
    callback_url: str,
    token_callback: Callable[[str, Dict[str, Any]], None],
    window_title: Optional[str] = None
) -> str:
    """Register a handler with the global URL handler."""
    handler = get_global_url_handler()
    return handler.register_handler(window_id, callback_url, token_callback, window_title)


def launch_global_oauth(window_id: str, auth_url: str) -> bool:
    """Launch OAuth flow using global handler."""
    handler = get_global_url_handler()
    handler_id = handler.get_handler_for_window(window_id)
    if not handler_id:
        return False
    
    state = f"{window_id}_{int(time.time())}"
    return handler.launch_oauth_flow(handler_id, auth_url, state)

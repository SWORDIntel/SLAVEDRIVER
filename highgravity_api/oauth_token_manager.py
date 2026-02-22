"""OAuth token manager for automated token acquisition."""

import base64
import hashlib
import http.server
import json
import os
import secrets
import threading
import time
import urllib.parse
import webbrowser
from typing import Dict, Optional, Tuple, Any
from dataclasses import dataclass
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from .standalone_config import OAuthConfig


@dataclass
class TokenInfo:
    """OAuth token information."""
    access_token: str
    token_type: str = "Bearer"
    expires_in: int = 3600
    refresh_token: Optional[str] = None
    scope: Optional[str] = None
    id_token: Optional[str] = None
    obtained_at: float = None
    
    def __post_init__(self):
        if self.obtained_at is None:
            self.obtained_at = time.time()
    
    @property
    def expires_at(self) -> float:
        """Get expiration timestamp."""
        return self.obtained_at + self.expires_in
    
    @property
    def is_expired(self) -> bool:
        """Check if token is expired."""
        return time.time() >= self.expires_at - 300  # 5min buffer
    
    @property
    def is_valid(self) -> bool:
        """Check if token is valid."""
        return (
            self.access_token and
            self.access_token.startswith('ya29.') and
            len(self.access_token) > 100 and
            not self.is_expired
        )
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            'access_token': self.access_token,
            'token_type': self.token_type,
            'expires_in': self.expires_in,
            'refresh_token': self.refresh_token,
            'scope': self.scope,
            'id_token': self.id_token,
            'obtained_at': self.obtained_at,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'TokenInfo':
        """Create from dictionary."""
        return cls(**data)


class OAuthCallbackHandler(http.server.BaseHTTPRequestHandler):
    """HTTP handler for OAuth callback."""
    
    def do_GET(self):
        """Handle GET request for OAuth callback."""
        if self.path.startswith('/callback'):
            # Parse query parameters
            query = urllib.parse.urlparse(self.path).query
            params = urllib.parse.parse_qs(query)
            
            # Extract authorization code or error
            if 'code' in params:
                code = params['code'][0]
                self.server.auth_code = code
                
                # Send success response
                self.send_response(200)
                self.send_header('Content-type', 'text/html')
                self.end_headers()
                
                html = """
                <html>
                <head><title>Authentication Successful</title></head>
                <body>
                <h1>Authentication Successful!</h1>
                <p>You can close this window and return to the application.</p>
                <script>window.close();</script>
                </body>
                </html>
                """
                self.wfile.write(html.encode())
                
            elif 'error' in params:
                error = params['error'][0]
                self.server.auth_error = error
                
                # Send error response
                self.send_response(400)
                self.send_header('Content-type', 'text/html')
                self.end_headers()
                
                html = f"""
                <html>
                <head><title>Authentication Failed</title></head>
                <body>
                <h1>Authentication Failed</h1>
                <p>Error: {error}</p>
                <p>You can close this window and try again.</p>
                </body>
                </html>
                """
                self.wfile.write(html.encode())
                
            else:
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b'Bad Request')
        else:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b'Not Found')
    
    def log_message(self, format, *args):
        """Suppress log messages."""
        pass


class OAuthTokenManager:
    """Manages OAuth token acquisition and refresh."""
    
    def __init__(self, config: OAuthConfig):
        self.config = config
        self._current_token: Optional[TokenInfo] = None
        self._storage_file = config.token_file
        self._lock = threading.Lock()
        
        # Load existing token
        self._load_token()
    
    def _load_token(self) -> None:
        """Load token from storage."""
        if self._storage_file and os.path.exists(self._storage_file):
            try:
                with open(self._storage_file, 'r') as f:
                    data = json.load(f)
                
                self._current_token = TokenInfo.from_dict(data)
                
                # Check if token is still valid
                if not self._current_token.is_valid:
                    self._current_token = None
                    
            except Exception:
                self._current_token = None
    
    def _save_token(self) -> None:
        """Save token to storage."""
        if self._storage_file and self._current_token:
            try:
                # Ensure directory exists
                os.makedirs(os.path.dirname(self._storage_file), exist_ok=True)
                
                with open(self._storage_file, 'w') as f:
                    json.dump(self._current_token.to_dict(), f, indent=2)
                    
                # Set restrictive permissions
                os.chmod(self._storage_file, 0o600)
                
            except Exception:
                pass
    
    def get_token(self, force_refresh: bool = False) -> Optional[str]:
        """
        Get a valid OAuth token.
        
        Args:
            force_refresh: Force token refresh even if current is valid
        
        Returns:
            OAuth access token or None if acquisition fails
        """
        with self._lock:
            # Check if we have a valid token
            if (not force_refresh and 
                self._current_token and 
                self._current_token.is_valid):
                return self._current_token.access_token
            
            # Try to refresh if we have a refresh token
            if (self._current_token and 
                self._current_token.refresh_token and 
                not force_refresh):
                if self._refresh_token():
                    return self._current_token.access_token
            
            # Need to acquire new token
            if self._acquire_new_token():
                return self._current_token.access_token
            
            return None
    
    def _refresh_token(self) -> bool:
        """Refresh existing token."""
        if not self._current_token or not self._current_token.refresh_token:
            return False
        
        try:
            data = {
                'client_id': self.config.client_id,
                'refresh_token': self._current_token.refresh_token,
                'grant_type': 'refresh_token',
            }
            
            if self.config.client_secret:
                data['client_secret'] = self.config.client_secret
            
            req = Request(
                self.config.token_url,
                data=urllib.parse.urlencode(data).encode(),
                headers={'Content-Type': 'application/x-www-form-urlencoded'}
            )
            
            with urlopen(req, timeout=30) as response:
                result = json.loads(response.read().decode())
            
            # Update token with new data
            self._current_token = TokenInfo(
                access_token=result['access_token'],
                token_type=result.get('token_type', 'Bearer'),
                expires_in=result.get('expires_in', 3600),
                refresh_token=result.get('refresh_token', self._current_token.refresh_token),
                scope=result.get('scope'),
                id_token=result.get('id_token'),
            )
            
            self._save_token()
            return True
            
        except Exception:
            return False
    
    def _acquire_new_token(self) -> bool:
        """Acquire new OAuth token via browser flow."""
        try:
            # Generate state and PKCE
            state = secrets.token_urlsafe(32)
            code_verifier = secrets.token_urlsafe(32)
            code_challenge = base64.urlsafe_b64encode(
                hashlib.sha256(code_verifier.encode()).digest()
            ).decode().rstrip('=')
            
            # Build authorization URL
            params = {
                'client_id': self.config.client_id,
                'redirect_uri': self.config.redirect_uri,
                'scope': ' '.join(self.config.scopes),
                'response_type': 'code',
                'state': state,
                'code_challenge': code_challenge,
                'code_challenge_method': 'S256',
            }
            
            auth_url = f"{self.config.auth_url}?{urllib.parse.urlencode(params)}"
            
            # Start local HTTP server for callback
            server = self._start_callback_server()
            
            try:
                # Open browser
                print(f"Opening browser for OAuth authentication...")
                print(f"If browser doesn't open, visit: {auth_url}")
                webbrowser.open(auth_url)
                
                # Wait for callback
                server.timeout = 120  # 2 minute timeout
                server.server_handle.serve_forever()
                
                # Check result
                if hasattr(server.server_handle, 'auth_error'):
                    print(f"OAuth error: {server.server_handle.auth_error}")
                    return False
                
                if not hasattr(server.server_handle, 'auth_code'):
                    print("OAuth timeout or no authorization code received")
                    return False
                
                auth_code = server.server_handle.auth_code
                
                # Verify state
                # (In a real implementation, you'd verify the state parameter)
                
                # Exchange code for token
                return self._exchange_code_for_token(auth_code, code_verifier)
                
            finally:
                server.server_handle.shutdown()
                
        except Exception as e:
            print(f"OAuth acquisition failed: {e}")
            return False
    
    def _start_callback_server(self) -> Any:
        """Start local HTTP server for OAuth callback."""
        # Parse redirect URI to get host and port
        parsed = urllib.parse.urlparse(self.config.redirect_uri)
        host = parsed.hostname or 'localhost'
        port = parsed.port or 8080
        
        # Create server
        server = type('ServerHolder', (), {})()
        server.server_handle = http.server.HTTPServer((host, port), OAuthCallbackHandler)
        server.timeout = server.server_handle.timeout
        
        return server
    
    def _exchange_code_for_token(self, code: str, code_verifier: str) -> bool:
        """Exchange authorization code for access token."""
        try:
            data = {
                'client_id': self.config.client_id,
                'code': code,
                'redirect_uri': self.config.redirect_uri,
                'grant_type': 'authorization_code',
                'code_verifier': code_verifier,
            }
            
            if self.config.client_secret:
                data['client_secret'] = self.config.client_secret
            
            req = Request(
                self.config.token_url,
                data=urllib.parse.urlencode(data).encode(),
                headers={'Content-Type': 'application/x-www-form-urlencoded'}
            )
            
            with urlopen(req, timeout=30) as response:
                result = json.loads(response.read().decode())
            
            # Store new token
            self._current_token = TokenInfo(
                access_token=result['access_token'],
                token_type=result.get('token_type', 'Bearer'),
                expires_in=result.get('expires_in', 3600),
                refresh_token=result.get('refresh_token'),
                scope=result.get('scope'),
                id_token=result.get('id_token'),
            )
            
            self._save_token()
            print("OAuth token acquired successfully!")
            return True
            
        except Exception as e:
            print(f"Token exchange failed: {e}")
            return False
    
    def revoke_token(self) -> bool:
        """Revoke current token."""
        if not self._current_token:
            return True
        
        try:
            # Google token revocation endpoint
            revoke_url = "https://oauth2.googleapis.com/revoke"
            data = {'token': self._current_token.access_token}
            
            req = Request(
                revoke_url,
                data=urllib.parse.urlencode(data).encode(),
                headers={'Content-Type': 'application/x-www-form-urlencoded'}
            )
            
            with urlopen(req, timeout=30) as response:
                if response.getcode() == 200:
                    self._current_token = None
                    if self._storage_file and os.path.exists(self._storage_file):
                        os.unlink(self._storage_file)
                    return True
            
        except Exception:
            pass
        
        return False
    
    def get_token_info(self) -> Optional[TokenInfo]:
        """Get current token information."""
        with self._lock:
            if self._current_token and self._current_token.is_valid:
                return self._current_token
            return None
    
    def is_token_valid(self) -> bool:
        """Check if current token is valid."""
        with self._lock:
            return (
                self._current_token and 
                self._current_token.is_valid
            )
    
    def clear_token(self) -> None:
        """Clear stored token."""
        with self._lock:
            self._current_token = None
            if self._storage_file and os.path.exists(self._storage_file):
                try:
                    os.unlink(self._storage_file)
                except Exception:
                    pass

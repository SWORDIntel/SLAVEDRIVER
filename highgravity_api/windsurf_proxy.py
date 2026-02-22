"""Windsurf Proxy - Redirect Windsurf calls to Antigravity backend through HIGHGRAVITY API."""

import json
import socket
import ssl
import threading
import time
from typing import Dict, Optional, Callable, Any, List
from urllib.parse import urlparse, parse_qs
import http.server
import socketserver

from .secure_config import get_config_manager
from .custom_url_handler import PerWindowOAuthManager
from .direct_backend import DirectBackendClient
from .local_lsp import LocalLSPServer
from .routing import RoutingProof


class WindsurfProxyHandler:
    """Handler for Windsurf API calls proxied to Antigravity backend."""
    
    def __init__(self, highgravity_api):
        self.api = highgravity_api
        self.request_count = 0
        self.error_count = 0
        self._handlers: Dict[str, Callable] = {
            'generateContent': self._handle_generate_content,
            'streamGenerateContent': self._handle_stream_content,
            'countTokens': self._handle_count_tokens,
            'embedContent': self._handle_embed_content,
            'batchEmbedContents': self._handle_batch_embed,
        }
    
    def handle_request(self, endpoint: str, data: Dict[str, Any], 
                      headers: Dict[str, str]) -> Dict[str, Any]:
        """Handle a Windsurf API request."""
        self.request_count += 1
        
        try:
            # Extract the actual API method from endpoint
            method = self._extract_method(endpoint)
            
            if method in self._handlers:
                # Route through HIGHGRAVITY API with evasion/telemetry
                return self._handlers[method](data, headers)
            else:
                # Pass through to backend directly
                return self._passthrough_request(endpoint, data, headers)
                
        except Exception as e:
            self.error_count += 1
            return {
                'error': str(e),
                'status': 'error',
                'request_id': f"windsurf_{int(time.time())}_{self.request_count}"
            }
    
    def _extract_method(self, endpoint: str) -> str:
        """Extract API method from endpoint path."""
        # Parse endpoint like: /v1beta/models/gemini-pro:generateContent
        parts = endpoint.split(':')
        if len(parts) > 1:
            return parts[-1]
        return endpoint.split('/')[-1]
    
    def _handle_generate_content(self, data: Dict[str, Any], 
                                  headers: Dict[str, str]) -> Dict[str, Any]:
        """Handle generateContent requests with HIGHGRAVITY routing."""
        # Apply evasion if enabled
        if self.api.config.enable_evasion and self.api._evasion:
            data = self.api._evasion.apply_evasion(data)
        
        # Log telemetry if enabled
        if self.api.config.enable_telemetry and self.api._telemetry:
            self.api._telemetry.log_event(
                event_type='windsurf_request',
                data={'endpoint': 'generateContent', 'model': data.get('model', 'unknown')}
            )
        
        # Route through backend client
        response = self.api._backend_client.make_request(
            method='generateContent',
            params=data,
            token=self.api._current_token
        )
        
        # Apply post-processing if needed
        if self.api.config.enable_evasion and self.api._evasion:
            response = self.api._evasion.post_process(response)
        
        return response.to_dict() if hasattr(response, 'to_dict') else response
    
    def _handle_stream_content(self, data: Dict[str, Any], 
                              headers: Dict[str, str]) -> Dict[str, Any]:
        """Handle streaming content requests."""
        # Similar to generateContent but with streaming support
        if self.api.config.enable_evasion and self.api._evasion:
            data = self.api._evasion.apply_evasion(data)
        
        # Create routing proof for streaming
        if self.api._router:
            proof = self.api._router.get_routing_proof('stream', data)
            data['_routing_proof'] = proof.to_dict() if hasattr(proof, 'to_dict') else proof
        
        return self._handle_generate_content(data, headers)
    
    def _handle_count_tokens(self, data: Dict[str, Any], 
                            headers: Dict[str, str]) -> Dict[str, Any]:
        """Handle token counting requests."""
        response = self.api._backend_client.make_request(
            method='countTokens',
            params=data,
            token=self.api._current_token
        )
        return response.to_dict() if hasattr(response, 'to_dict') else response
    
    def _handle_embed_content(self, data: Dict[str, Any], 
                             headers: Dict[str, str]) -> Dict[str, Any]:
        """Handle embedding requests."""
        response = self.api._backend_client.make_request(
            method='embedContent',
            params=data,
            token=self.api._current_token
        )
        return response.to_dict() if hasattr(response, 'to_dict') else response
    
    def _handle_batch_embed(self, data: Dict[str, Any], 
                           headers: Dict[str, str]) -> Dict[str, Any]:
        """Handle batch embedding requests."""
        response = self.api._backend_client.make_request(
            method='batchEmbedContents',
            params=data,
            token=self.api._current_token
        )
        return response.to_dict() if hasattr(response, 'to_dict') else response
    
    def _passthrough_request(self, endpoint: str, data: Dict[str, Any], 
                            headers: Dict[str, str]) -> Dict[str, Any]:
        """Pass through unknown requests to backend."""
        response = self.api._backend_client.make_request(
            method='passthrough',
            params={'endpoint': endpoint, 'data': data},
            token=self.api._current_token
        )
        return response.to_dict() if hasattr(response, 'to_dict') else response
    
    def get_stats(self) -> Dict[str, Any]:
        """Get proxy statistics."""
        return {
            'request_count': self.request_count,
            'error_count': self.error_count,
            'success_rate': (self.request_count - self.error_count) / max(self.request_count, 1),
            'handlers': list(self._handlers.keys())
        }


class WindsurfProxyServer:
    """HTTP server that proxies Windsurf requests to Antigravity backend."""
    
    def __init__(self, highgravity_api, host: str = 'localhost', port: int = 9999):
        self.api = highgravity_api
        self.host = host
        self.port = port
        self.handler = WindsurfProxyHandler(highgravity_api)
        self._server = None
        self._running = False
        self._thread = None
    
    def start(self, blocking: bool = False):
        """Start the proxy server."""
        if self._running:
            return True
        
        try:
            self._server = socketserver.TCPServer((self.host, self.port), 
                                                   self._create_handler_class())
            self._running = True
            
            if blocking:
                print(f"Windsurf Proxy running on {self.host}:{self.port}")
                self._server.serve_forever()
            else:
                self._thread = threading.Thread(target=self._server.serve_forever)
                self._thread.daemon = True
                self._thread.start()
                print(f"Windsurf Proxy started on {self.host}:{self.port}")
            
            return True
            
        except Exception as e:
            print(f"Failed to start Windsurf Proxy: {e}")
            return False
    
    def stop(self):
        """Stop the proxy server."""
        if self._server:
            self._server.shutdown()
            self._server.server_close()
        
        if self._thread:
            self._thread.join(timeout=5)
        
        self._running = False
        print("Windsurf Proxy stopped")
    
    def _create_handler_class(self):
        """Create HTTP request handler class."""
        handler = self.handler
        
        class ProxyHandler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                """Handle POST requests."""
                try:
                    content_length = int(self.headers.get('Content-Length', 0))
                    body = self.rfile.read(content_length)
                    data = json.loads(body.decode('utf-8'))
                    
                    # Extract headers
                    headers = dict(self.headers)
                    
                    # Handle the request
                    response = handler.handle_request(self.path, data, headers)
                    
                    # Send response
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/json')
                    self.end_headers()
                    self.wfile.write(json.dumps(response).encode())
                    
                except Exception as e:
                    self.send_response(500)
                    self.send_header('Content-Type', 'application/json')
                    self.end_headers()
                    error_response = {'error': str(e)}
                    self.wfile.write(json.dumps(error_response).encode())
            
            def do_GET(self):
                """Handle GET requests."""
                if self.path == '/health':
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/json')
                    self.end_headers()
                    health = {
                        'status': 'healthy',
                        'proxy_stats': handler.get_stats()
                    }
                    self.wfile.write(json.dumps(health).encode())
                else:
                    self.send_response(404)
                    self.end_headers()
            
            def log_message(self, format, *args):
                """Suppress default logging."""
                pass
        
        return ProxyHandler
    
    def is_running(self) -> bool:
        """Check if server is running."""
        return self._running
    
    def get_stats(self) -> Dict[str, Any]:
        """Get proxy statistics."""
        return {
            'running': self._running,
            'host': self.host,
            'port': self.port,
            'handler_stats': self.handler.get_stats()
        }


class WindsurfIntegration:
    """Integration layer for Windsurf IDE with HIGHGRAVITY API."""
    
    def __init__(self, highgravity_api, enable_proxy: bool = True):
        self.api = highgravity_api
        self.enable_proxy = enable_proxy
        self.proxy_server: Optional[WindsurfProxyServer] = None
        self._initialized = False
    
    def initialize(self) -> bool:
        """Initialize Windsurf integration."""
        if self._initialized:
            return True
        
        try:
            # Start proxy server if enabled
            if self.enable_proxy:
                self.proxy_server = WindsurfProxyServer(
                    self.api,
                    host='localhost',
                    port=9999
                )
                if not self.proxy_server.start(blocking=False):
                    return False
            
            self._initialized = True
            return True
            
        except Exception as e:
            print(f"Windsurf integration initialization failed: {e}")
            return False
    
    def shutdown(self):
        """Shutdown Windsurf integration."""
        if self.proxy_server:
            self.proxy_server.stop()
        
        self._initialized = False
    
    def get_proxy_url(self) -> str:
        """Get the proxy URL for Windsurf to use."""
        if self.proxy_server:
            return f"http://{self.proxy_server.host}:{self.proxy_server.port}"
        return ""
    
    def configure_windsurf_settings(self) -> Dict[str, str]:
        """Get Windsurf configuration settings."""
        return {
            'api_endpoint': self.get_proxy_url(),
            'backend': 'highgravity_antigravity',
            'mode': 'secondary',
            'features': {
                'evasion': self.api.config.enable_evasion,
                'telemetry': self.api.config.enable_telemetry,
                'rate_limit_bypass': self.api.config.enable_limit_monitoring,
                'per_window_auth': self.api.config.enable_per_window_auth
            }
        }
    
    def get_status(self) -> Dict[str, Any]:
        """Get integration status."""
        return {
            'initialized': self._initialized,
            'proxy_enabled': self.enable_proxy,
            'proxy_running': self.proxy_server.is_running() if self.proxy_server else False,
            'proxy_url': self.get_proxy_url(),
            'proxy_stats': self.proxy_server.get_stats() if self.proxy_server else {}
        }


# Global integration instance
_global_windsurf_integration = None


def get_windsurf_integration(highgravity_api = None, enable_proxy: bool = True):
    """Get global Windsurf integration instance."""
    global _global_windsurf_integration
    if _global_windsurf_integration is None and highgravity_api is not None:
        _global_windsurf_integration = WindsurfIntegration(highgravity_api, enable_proxy)
    return _global_windsurf_integration


def setup_windsurf_proxy(highgravity_api, port: int = 9999) -> WindsurfProxyServer:
    """Setup and start Windsurf proxy server."""
    proxy = WindsurfProxyServer(highgravity_api, port=port)
    proxy.start(blocking=False)
    return proxy

"""Local LSP server emulation for standalone API."""

import json
import socket
import threading
import time
from typing import Dict, Optional, Any, Callable
from dataclasses import dataclass

from .direct_backend import DirectBackendClient, GrpcResponse


@dataclass
class LSPRequest:
    """LSP JSON-RPC request."""
    id: Optional[str]
    method: str
    params: Optional[Dict]
    timestamp: float
    
    def to_dict(self) -> Dict:
        """Convert to dictionary."""
        result = {
            "jsonrpc": "2.0",
            "method": self.method,
        }
        if self.id is not None:
            result["id"] = self.id
        if self.params is not None:
            result["params"] = self.params
        return result


@dataclass
class LSPResponse:
    """LSP JSON-RPC response."""
    id: Optional[str]
    result: Optional[Dict]
    error: Optional[Dict]
    timestamp: float
    
    def to_dict(self) -> Dict:
        """Convert to dictionary."""
        result = {
            "jsonrpc": "2.0",
        }
        if self.id is not None:
            result["id"] = self.id
        if self.result is not None:
            result["result"] = self.result
        if self.error is not None:
            result["error"] = self.error
        return result


class LocalLSPServer:
    """Local LSP server that forwards to backend."""
    
    def __init__(self, host: str = "127.0.0.1", port: Optional[int] = None,
                 backend_client: Optional[DirectBackendClient] = None):
        self.host = host
        self.port = port
        self.backend_client = backend_client
        
        self._server_socket: Optional[socket.socket] = None
        self._running = False
        self._server_thread: Optional[threading.Thread] = None
        self._clients: Dict[str, socket.socket] = {}
        self._request_handlers: Dict[str, Callable] = {}
        
        # Register default handlers
        self._register_default_handlers()
    
    def _register_default_handlers(self):
        """Register default LSP method handlers."""
        self._request_handlers.update({
            'initialize': self._handle_initialize,
            'initialized': self._handle_initialized,
            'textDocument/completion': self._handle_completion,
            'textDocument/hover': self._handle_hover,
            'textDocument/definition': self._handle_definition,
            'textDocument/references': self._handle_references,
            'textDocument/documentSymbol': self._handle_document_symbol,
            'workspace/symbol': self._handle_workspace_symbol,
            'shutdown': self._handle_shutdown,
            'exit': self._handle_exit,
            '$/alive': self._handle_alive,
            '$/cancelRequest': self._handle_cancel_request,
        })
    
    def start(self, block: bool = False) -> bool:
        """Start the LSP server."""
        try:
            # Auto-assign port if not specified
            if self.port is None:
                sock = socket.socket()
                sock.bind((self.host, 0))
                self.port = sock.getsockname()[1]
                sock.close()
            
            # Create server socket
            self._server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._server_socket.bind((self.host, self.port))
            self._server_socket.listen(5)
            
            self._running = True
            
            # Start server thread
            self._server_thread = threading.Thread(
                target=self._server_loop,
                daemon=True
            )
            self._server_thread.start()
            
            if block:
                self._server_thread.join()
            
            return True
            
        except Exception:
            self._running = False
            return False
    
    def stop(self) -> None:
        """Stop the LSP server."""
        self._running = False
        
        # Close server socket
        if self._server_socket:
            try:
                self._server_socket.close()
            except Exception:
                pass
            self._server_socket = None
        
        # Close all client connections
        for client in self._clients.values():
            try:
                client.close()
            except Exception:
                pass
        self._clients.clear()
        
        # Wait for server thread
        if self._server_thread:
            self._server_thread.join(timeout=5.0)
            self._server_thread = None
    
    def is_running(self) -> bool:
        """Check if server is running."""
        return self._running
    
    def get_endpoint(self) -> str:
        """Get server endpoint."""
        return f"{self.host}:{self.port}"
    
    def _server_loop(self) -> None:
        """Main server loop."""
        while self._running:
            try:
                # Accept new connection
                client_socket, client_addr = self._server_socket.accept()
                client_id = f"{client_addr[0]}:{client_addr[1]}:{time.time()}"
                self._clients[client_id] = client_socket
                
                # Start client handler thread
                client_thread = threading.Thread(
                    target=self._handle_client,
                    args=(client_socket, client_id),
                    daemon=True
                )
                client_thread.start()
                
            except Exception:
                if self._running:
                    time.sleep(0.1)
    
    def _handle_client(self, client_socket: socket.socket, client_id: str) -> None:
        """Handle client connection."""
        try:
            while self._running:
                # Read request
                request_data = self._read_lsp_message(client_socket)
                if request_data is None:
                    break
                
                # Parse request
                try:
                    request = json.loads(request_data.decode())
                except json.JSONDecodeError:
                    continue
                
                # Create LSP request object
                lsp_request = LSPRequest(
                    id=request.get('id'),
                    method=request.get('method'),
                    params=request.get('params'),
                    timestamp=time.time()
                )
                
                # Handle request
                response = self._handle_request(lsp_request)
                
                # Send response
                if response:
                    response_data = json.dumps(response.to_dict()).encode()
                    self._send_lsp_message(client_socket, response_data)
                
        except Exception:
            pass
        finally:
            # Clean up client
            if client_id in self._clients:
                del self._clients[client_id]
            try:
                client_socket.close()
            except Exception:
                pass
    
    def _read_lsp_message(self, client_socket: socket.socket) -> Optional[bytes]:
        """Read LSP message from socket."""
        try:
            # Read Content-Length header
            header_data = b""
            while b"\r\n\r\n" not in header_data:
                chunk = client_socket.recv(1024)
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
                chunk = client_socket.recv(content_length - len(body_data))
                if not chunk:
                    return None
                body_data += chunk
            
            return body_data
            
        except Exception:
            return None
    
    def _send_lsp_message(self, client_socket: socket.socket, message: bytes) -> None:
        """Send LSP message to socket."""
        try:
            # Add Content-Length header
            header = f"Content-Length: {len(message)}\r\n\r\n"
            client_socket.sendall(header.encode() + message)
        except Exception:
            pass
    
    def _handle_request(self, request: LSPRequest) -> Optional[LSPResponse]:
        """Handle LSP request."""
        handler = self._request_handlers.get(request.method)
        if handler:
            try:
                return handler(request)
            except Exception as e:
                return LSPResponse(
                    id=request.id,
                    result=None,
                    error={
                        "code": -32603,
                        "message": f"Internal error: {e}"
                    },
                    timestamp=time.time()
                )
        else:
            # Unknown method
            return LSPResponse(
                id=request.id,
                result=None,
                error={
                    "code": -32601,
                    "message": f"Method not found: {request.method}"
                },
                timestamp=time.time()
            )
    
    def _handle_initialize(self, request: LSPRequest) -> LSPResponse:
        """Handle initialize request."""
        # Return basic LSP server capabilities
        result = {
            "capabilities": {
                "textDocumentSync": 1,
                "completionProvider": {
                    "resolveProvider": False,
                    "triggerCharacters": [".", "(", "["]
                },
                "hoverProvider": True,
                "definitionProvider": True,
                "referencesProvider": True,
                "documentSymbolProvider": True,
                "workspaceSymbolProvider": True,
            },
            "serverInfo": {
                "name": "highgravity-lsp",
                "version": "1.0.0"
            }
        }
        
        return LSPResponse(
            id=request.id,
            result=result,
            error=None,
            timestamp=time.time()
        )
    
    def _handle_initialized(self, request: LSPRequest) -> LSPResponse:
        """Handle initialized notification."""
        # No response needed for notifications
        return None
    
    def _handle_completion(self, request: LSPRequest) -> LSPResponse:
        """Handle completion request."""
        if not self.backend_client:
            return LSPResponse(
                id=request.id,
                result={"items": []},
                error=None,
                timestamp=time.time()
            )
        
        try:
            # Forward to backend as CompleteCode
            # Convert LSP params to backend format
            params = request.params or {}
            text_document = params.get('textDocument', {})
            position = params.get('position', {})
            
            # Create backend request (simplified)
            backend_request = json.dumps({
                'uri': text_document.get('uri', ''),
                'line': position.get('line', 0),
                'character': position.get('character', 0),
            }).encode()
            
            # Call backend
            response = self.backend_client.complete_code(
                oauth_token="",  # Would need to be provided
                request_data=backend_request
            )
            
            # Convert backend response to LSP format
            if response.is_success and response.data:
                try:
                    backend_result = json.loads(response.data.decode())
                    items = self._convert_completion_result(backend_result)
                except Exception:
                    items = []
            else:
                items = []
            
            return LSPResponse(
                id=request.id,
                result={"items": items},
                error=None,
                timestamp=time.time()
            )
            
        except Exception:
            return LSPResponse(
                id=request.id,
                result={"items": []},
                error=None,
                timestamp=time.time()
            )
    
    def _handle_hover(self, request: LSPRequest) -> LSPResponse:
        """Handle hover request."""
        return LSPResponse(
            id=request.id,
            result={
                "contents": {"kind": "plaintext", "value": "Hover info not available in standalone mode"},
                "range": {"start": {"line": 0, "character": 0}, "end": {"line": 0, "character": 0}}
            },
            error=None,
            timestamp=time.time()
        )
    
    def _handle_definition(self, request: LSPRequest) -> LSPResponse:
        """Handle definition request."""
        return LSPResponse(
            id=request.id,
            result=None,  # No definition available
            error=None,
            timestamp=time.time()
        )
    
    def _handle_references(self, request: LSPResponse) -> LSPResponse:
        """Handle references request."""
        return LSPResponse(
            id=request.id,
            result=[],  # No references available
            error=None,
            timestamp=time.time()
        )
    
    def _handle_document_symbol(self, request: LSPRequest) -> LSPResponse:
        """Handle document symbol request."""
        return LSPResponse(
            id=request.id,
            result=[],  # No symbols available
            error=None,
            timestamp=time.time()
        )
    
    def _handle_workspace_symbol(self, request: LSPRequest) -> LSPResponse:
        """Handle workspace symbol request."""
        return LSPResponse(
            id=request.id,
            result=[],  # No workspace symbols available
            error=None,
            timestamp=time.time()
        )
    
    def _handle_shutdown(self, request: LSPRequest) -> LSPResponse:
        """Handle shutdown request."""
        return LSPResponse(
            id=request.id,
            result=None,
            error=None,
            timestamp=time.time()
        )
    
    def _handle_exit(self, request: LSPRequest) -> LSPResponse:
        """Handle exit notification."""
        # No response needed, but stop server
        self.stop()
        return None
    
    def _handle_alive(self, request: LSPRequest) -> LSPResponse:
        """Handle $/alive request."""
        return LSPResponse(
            id=request.id,
            result={"alive": True},
            error=None,
            timestamp=time.time()
        )
    
    def _handle_cancel_request(self, request: LSPRequest) -> LSPResponse:
        """Handle $/cancelRequest notification."""
        # No response needed for notifications
        return None
    
    def _convert_completion_result(self, backend_result: Dict) -> list:
        """Convert backend completion result to LSP format."""
        # This would need to be adapted based on actual backend format
        items = []
        
        # Example conversion (adjust based on actual backend response)
        if 'completions' in backend_result:
            for completion in backend_result['completions']:
                item = {
                    "label": completion.get('text', ''),
                    "kind": completion.get('kind', 1),  # Text kind
                    "detail": completion.get('detail', ''),
                    "documentation": completion.get('documentation', ''),
                    "insertText": completion.get('insertText', completion.get('text', '')),
                }
                items.append(item)
        
        return items
    
    def register_handler(self, method: str, handler: Callable) -> None:
        """Register custom method handler."""
        self._request_handlers[method] = handler
    
    def unregister_handler(self, method: str) -> None:
        """Unregister method handler."""
        if method in self._request_handlers:
            del self._request_handlers[method]
    
    def set_backend_client(self, client: DirectBackendClient) -> None:
        """Set backend client for forwarding requests."""
        self.backend_client = client
    
    def __enter__(self):
        """Context manager entry."""
        self.start()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.stop()
        return False

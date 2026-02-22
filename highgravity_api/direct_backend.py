"""Direct backend client for Google CloudCode API."""

import struct
import ssl
import socket
import time
from typing import Dict, Optional, Any, Tuple
from dataclasses import dataclass

# CloudCode gRPC endpoints
CLOUDCODE_SERVICE = "google.internal.cloud.code.v1internal.CloudCode"
CLOUDCODE_ENDPOINTS = {
    "CompleteCode": f"/{CLOUDCODE_SERVICE}/CompleteCode",
    "GenerateCode": f"/{CLOUDCODE_SERVICE}/GenerateCode",
    "GenerateChat": f"/{CLOUDCODE_SERVICE}/GenerateChat",
    "InternalAtomicAgenticChat": f"/{CLOUDCODE_SERVICE}/InternalAtomicAgenticChat",
    "ListModelConfigs": f"/{CLOUDCODE_SERVICE}/ListModelConfigs",
    "ListAgents": f"/{CLOUDCODE_SERVICE}/ListAgents",
    "ListExperiments": f"/{CLOUDCODE_SERVICE}/ListExperiments",
    "ListRemoteRepositories": f"/{CLOUDCODE_SERVICE}/ListRemoteRepositories",
    "GetCodeAssistGlobalUserSetting": f"/{CLOUDCODE_SERVICE}/GetCodeAssistGlobalUserSetting",
    "SetCodeAssistGlobalUserSetting": f"/{CLOUDCODE_SERVICE}/SetCodeAssistGlobalUserSetting",
    "FetchCodeCustomizationState": f"/{CLOUDCODE_SERVICE}/FetchCodeCustomizationState",
    "LoadCodeAssist": f"/{CLOUDCODE_SERVICE}/LoadCodeAssist",
    "ListCloudAICompanionProjects": f"/{CLOUDCODE_SERVICE}/ListCloudAICompanionProjects",
    "MigrateDatabaseCode": f"/{CLOUDCODE_SERVICE}/MigrateDatabaseCode",
    "GetUserStatus": f"/{CLOUDCODE_SERVICE}/GetUserStatus",
    "RegisterGdmUser": f"/{CLOUDCODE_SERVICE}/RegisterGdmUser",
}

# gRPC status codes
GRPC_STATUS = {
    "0": "OK",
    "1": "CANCELLED",
    "2": "UNKNOWN",
    "3": "INVALID_ARGUMENT",
    "4": "DEADLINE_EXCEEDED",
    "5": "NOT_FOUND",
    "6": "ALREADY_EXISTS",
    "7": "PERMISSION_DENIED",
    "8": "RESOURCE_EXHAUSTED",
    "9": "FAILED_PRECONDITION",
    "10": "ABORTED",
    "13": "INTERNAL",
    "14": "UNAVAILABLE",
    "16": "UNAUTHENTICATED",
}


@dataclass
class GrpcResponse:
    """gRPC response wrapper."""
    status: str
    message: str
    data: Optional[bytes] = None
    headers: Dict[str, str] = None
    
    def __post_init__(self):
        if self.headers is None:
            self.headers = {}
    
    @property
    def is_success(self) -> bool:
        """Check if request was successful."""
        return self.status == "0"
    
    @property
    def is_error(self) -> bool:
        """Check if request failed."""
        return self.status != "0"
    
    @property
    def status_text(self) -> str:
        """Get status text."""
        return GRPC_STATUS.get(self.status, f"UNKNOWN({self.status})")


class DirectBackendClient:
    """Direct client for Google CloudCode gRPC API."""
    
    def __init__(self, host: str = "daily-cloudcode-pa.googleapis.com", 
                 port: int = 443, use_tls: bool = True):
        self.host = host
        self.port = port
        self.use_tls = use_tls
        self._socket: Optional[socket.socket] = None
        self._ssl_context: Optional[ssl.SSLContext] = None
        
        if use_tls:
            self._ssl_context = ssl.create_default_context()
    
    def connect(self, timeout: float = 10.0) -> bool:
        """Connect to backend server."""
        try:
            # Create socket
            self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._socket.settimeout(timeout)
            
            # Connect
            self._socket.connect((self.host, self.port))
            
            # Wrap with TLS if needed
            if self.use_tls and self._ssl_context:
                self._socket = self._ssl_context.wrap_socket(
                    self._socket, 
                    server_hostname=self.host
                )
            
            return True
            
        except Exception:
            self._socket = None
            return False
    
    def disconnect(self) -> None:
        """Close connection."""
        if self._socket:
            try:
                self._socket.close()
            except Exception:
                pass
            finally:
                self._socket = None
    
    def is_connected(self) -> bool:
        """Check if connected."""
        return self._socket is not None
    
    def _send_grpc_request(self, service: str, method: str, 
                          body: bytes = b"", headers: Dict[str, str] = None) -> GrpcResponse:
        """Send gRPC request."""
        if not self.is_connected():
            return GrpcResponse("14", "Not connected")
        
        if headers is None:
            headers = {}
        
        try:
            # Build gRPC frame
            # gRPC uses HTTP/2 with custom framing
            # For simplicity, we'll use HTTP/1.1 with gRPC over HTTP
            
            # Create HTTP request
            path = f"/{service}/{method}"
            
            # Build headers
            request_headers = {
                "POST": path,
                "Host": f"{self.host}:{self.port}",
                "Content-Type": "application/grpc",
                "User-Agent": "highgravity-api/1.0",
                "TE": "trailers",
                "grpc-timeout": "30S",
            }
            request_headers.update(headers)
            
            # Build request line
            request_line = f"POST {path} HTTP/1.1\r\n"
            
            # Add headers
            header_lines = []
            for key, value in request_headers.items():
                if key != "POST":
                    header_lines.append(f"{key}: {value}")
            
            # Add content length
            body_len = len(body) + 5  # Add gRPC message framing
            header_lines.append(f"Content-Length: {body_len}")
            
            # Build full request
            request = request_line + "\r\n".join(header_lines) + "\r\n\r\n"
            
            # Add gRPC message framing
            # gRPC uses: [compressed(1 byte)][message_length(4 bytes)][message]
            grpc_frame = struct.pack(">BI", 0, len(body)) + body
            
            # Send request
            self._socket.sendall(request.encode() + grpc_frame)
            
            # Read response
            response_data = self._read_http_response()
            
            # Parse response
            return self._parse_grpc_response(response_data)
            
        except Exception as e:
            return GrpcResponse("14", f"Network error: {e}")
    
    def _read_http_response(self, timeout: float = 30.0) -> bytes:
        """Read HTTP response from socket."""
        response_data = b""
        self._socket.settimeout(timeout)
        
        try:
            # Read headers first
            while b"\r\n\r\n" not in response_data:
                chunk = self._socket.recv(4096)
                if not chunk:
                    break
                response_data += chunk
            
            # Parse content length
            headers_str = response_data.split(b"\r\n\r\n")[0].decode()
            content_length = 0
            
            for line in headers_str.split("\r\n"):
                if line.lower().startswith("content-length:"):
                    try:
                        content_length = int(line.split(":", 1)[1].strip())
                    except ValueError:
                        pass
            
            # Read remaining body
            body_start = response_data.find(b"\r\n\r\n") + 4
            body_data = response_data[body_start:]
            
            while len(body_data) < content_length:
                chunk = self._socket.recv(min(4096, content_length - len(body_data)))
                if not chunk:
                    break
                body_data += chunk
            
            return response_data + body_data
            
        except socket.timeout:
            return response_data
    
    def _parse_grpc_response(self, response_data: bytes) -> GrpcResponse:
        """Parse gRPC HTTP response."""
        try:
            # Split headers and body
            parts = response_data.split(b"\r\n\r\n", 1)
            if len(parts) < 2:
                return GrpcResponse("2", "Invalid response")
            
            headers_part, body_part = parts
            
            # Parse headers
            headers = {}
            for line in headers_part.decode().split("\r\n")[1:]:  # Skip status line
                if ":" in line:
                    key, value = line.split(":", 1)
                    headers[key.strip().lower()] = value.strip()
            
            # Parse gRPC trailers for status
            grpc_status = "2"  # Default to UNKNOWN
            grpc_message = "Unknown error"
            
            # Check for gRPC status in trailers
            if "grpc-status" in headers:
                grpc_status = headers["grpc-status"]
                grpc_message = headers.get("grpc-message", "No message")
            
            # Extract gRPC message body if present
            grpc_data = None
            if len(body_part) >= 5:
                # Parse gRPC message framing
                compressed, msg_len = struct.unpack(">BI", body_part[:5])
                if len(body_part) >= 5 + msg_len:
                    grpc_data = body_part[5:5+msg_len]
            
            return GrpcResponse(
                status=grpc_status,
                message=grpc_message,
                data=grpc_data,
                headers=headers
            )
            
        except Exception as e:
            return GrpcResponse("2", f"Parse error: {e}")
    
    def call(self, service: str, method: str, body: bytes = b"", 
             headers: Dict[str, str] = None) -> GrpcResponse:
        """Make gRPC call."""
        return self._send_grpc_request(service, method, body, headers)
    
    def call_cloudcode(self, method: str, body: bytes = b"", 
                       oauth_token: str = None, csrf_token: str = None) -> GrpcResponse:
        """Call CloudCode service."""
        headers = {}
        
        if oauth_token:
            headers["Authorization"] = f"Bearer {oauth_token}"
        
        if csrf_token:
            headers["x-codeium-csrf-token"] = csrf_token
        
        return self.call(CLOUDCODE_SERVICE, method, body, headers)
    
    def get_user_status(self, oauth_token: str, csrf_token: str = None) -> GrpcResponse:
        """Get user status."""
        return self.call_cloudcode("GetUserStatus", b"", oauth_token, csrf_token)
    
    def register_gdm_user(self, oauth_token: str, user_data: bytes, 
                         csrf_token: str = None) -> GrpcResponse:
        """Register GDM user."""
        return self.call_cloudcode("RegisterGdmUser", user_data, oauth_token, csrf_token)
    
    def generate_code(self, oauth_token: str, request_data: bytes,
                     csrf_token: str = None) -> GrpcResponse:
        """Generate code."""
        return self.call_cloudcode("GenerateCode", request_data, oauth_token, csrf_token)
    
    def complete_code(self, oauth_token: str, request_data: bytes,
                      csrf_token: str = None) -> GrpcResponse:
        """Complete code."""
        return self.call_cloudcode("CompleteCode", request_data, oauth_token, csrf_token)
    
    def generate_chat(self, oauth_token: str, request_data: bytes,
                     csrf_token: str = None) -> GrpcResponse:
        """Generate chat response."""
        return self.call_cloudcode("GenerateChat", request_data, oauth_token, csrf_token)
    
    def list_model_configs(self, oauth_token: str, csrf_token: str = None) -> GrpcResponse:
        """List model configurations."""
        return self.call_cloudcode("ListModelConfigs", b"", oauth_token, csrf_token)
    
    def list_agents(self, oauth_token: str, csrf_token: str = None) -> GrpcResponse:
        """List available agents."""
        return self.call_cloudcode("ListAgents", b"", oauth_token, csrf_token)
    
    def get_code_assist_settings(self, oauth_token: str, csrf_token: str = None) -> GrpcResponse:
        """Get code assist global settings."""
        return self.call_cloudcode("GetCodeAssistGlobalUserSetting", b"", oauth_token, csrf_token)
    
    def set_code_assist_settings(self, oauth_token: str, settings_data: bytes,
                                csrf_token: str = None) -> GrpcResponse:
        """Set code assist global settings."""
        return self.call_cloudcode("SetCodeAssistGlobalUserSetting", settings_data, oauth_token, csrf_token)
    
    def test_connection(self, oauth_token: str = None) -> bool:
        """Test connection to backend."""
        try:
            # Try a simple call
            response = self.call_cloudcode("GetUserStatus", b"", oauth_token)
            return response.is_success or response.status in ["7", "16"]  # Auth errors count as success
        except Exception:
            return False
    
    def __enter__(self):
        """Context manager entry."""
        self.connect()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.disconnect()
        return False

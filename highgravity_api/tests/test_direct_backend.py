"""Test direct backend client."""

import pytest
import ssl
import socket
from unittest.mock import Mock, patch, MagicMock

from highgravity_api.direct_backend import (
    DirectBackendClient,
    GrpcResponse,
    CLOUDCODE_ENDPOINTS
)


class TestGrpcResponse:
    """Test GrpcResponse class."""
    
    def test_success_response(self):
        """Test successful response."""
        response = GrpcResponse(
            status="0",
            message="OK",
            data=b'{"result": "success"}'
        )
        
        assert response.is_success is True
        assert response.is_error is False
        assert response.status_text == "OK"
    
    def test_error_response(self):
        """Test error response."""
        response = GrpcResponse(
            status="7",
            message="Permission denied",
            data=None
        )
        
        assert response.is_success is False
        assert response.is_error is True
        assert response.status_text == "PERMISSION_DENIED"
    
    def test_unknown_status(self):
        """Test unknown status code."""
        response = GrpcResponse(
            status="99",
            message="Unknown error"
        )
        
        assert response.is_success is False
        assert response.status_text == "UNKNOWN(99)"


class TestDirectBackendClient:
    """Test DirectBackendClient class."""
    
    def test_client_creation(self):
        """Test client creation."""
        client = DirectBackendClient()
        
        assert client.host == "daily-cloudcode-pa.googleapis.com"
        assert client.port == 443
        assert client.use_tls is True
        assert client._socket is None
        assert client._ssl_context is not None
    
    def test_client_creation_custom(self):
        """Test client creation with custom parameters."""
        client = DirectBackendClient(
            host="custom.example.com",
            port=8080,
            use_tls=False
        )
        
        assert client.host == "custom.example.com"
        assert client.port == 8080
        assert client.use_tls is False
        assert client._ssl_context is None
    
    def test_connect_success(self):
        """Test successful connection."""
        client = DirectBackendClient()
        
        with patch('socket.socket') as mock_socket:
            mock_sock_instance = Mock()
            mock_socket.return_value = mock_sock_instance
            
            result = client.connect()
            
            assert result is True
            assert client._socket == mock_sock_instance
            mock_sock_instance.connect.assert_called_once_with(
                ("daily-cloudcode-pa.googleapis.com", 443)
            )
    
    def test_connect_with_tls(self):
        """Test connection with TLS."""
        client = DirectBackendClient(use_tls=True)
        
        with patch('socket.socket') as mock_socket, \
             patch('ssl.create_default_context') as mock_ssl:
            
            mock_sock_instance = Mock()
            mock_socket.return_value = mock_sock_instance
            
            mock_ssl_instance = Mock()
            mock_ssl.return_value = mock_ssl_instance
            
            mock_wrapped_sock = Mock()
            mock_ssl_instance.wrap_socket.return_value = mock_wrapped_sock
            
            result = client.connect()
            
            assert result is True
            assert client._socket == mock_wrapped_sock
            mock_ssl_instance.wrap_socket.assert_called_once_with(
                mock_sock_instance,
                server_hostname="daily-cloudcode-pa.googleapis.com"
            )
    
    def test_connect_failure(self):
        """Test connection failure."""
        client = DirectBackendClient()
        
        with patch('socket.socket') as mock_socket:
            mock_sock_instance = Mock()
            mock_sock_instance.connect.side_effect = Exception("Connection failed")
            mock_socket.return_value = mock_sock_instance
            
            result = client.connect()
            
            assert result is False
            assert client._socket is None
    
    def test_disconnect(self):
        """Test disconnection."""
        client = DirectBackendClient()
        
        # Setup mock socket
        mock_socket = Mock()
        client._socket = mock_socket
        
        client.disconnect()
        
        assert client._socket is None
        mock_socket.close.assert_called_once()
    
    def test_is_connected(self):
        """Test connection status."""
        client = DirectBackendClient()
        
        # Not connected
        assert client.is_connected() is False
        
        # Connected
        client._socket = Mock()
        assert client.is_connected() is True
    
    def test_call_success(self):
        """Test successful gRPC call."""
        client = DirectBackendClient()
        
        # Setup mock socket
        mock_socket = Mock()
        client._socket = mock_socket
        
        # Mock response data
        response_data = (
            b"HTTP/1.1 200 OK\r\n"
            b"Content-Type: application/grpc\r\n"
            b"grpc-status: 0\r\n"
            b"grpc-message: OK\r\n"
            b"Content-Length: 20\r\n"
            b"\r\n"
            b"\x00\x00\x00\x10test_response_data"
        )
        
        mock_socket.recv.side_effect = [
            response_data[:100],  # First chunk
            response_data[100:]   # Second chunk
        ]
        
        response = client.call("test.service", "test.method", b"test_data")
        
        assert response.is_success is True
        assert response.status == "0"
        assert response.message == "OK"
        assert response.data == b"test_response_data"
    
    def test_call_error_response(self):
        """Test gRPC call with error response."""
        client = DirectBackendClient()
        
        # Setup mock socket
        mock_socket = Mock()
        client._socket = mock_socket
        
        # Mock error response
        response_data = (
            b"HTTP/1.1 200 OK\r\n"
            b"Content-Type: application/grpc\r\n"
            b"grpc-status: 7\r\n"
            b"grpc-message: Permission denied\r\n"
            b"Content-Length: 0\r\n"
            b"\r\n"
            b"\x00\x00\x00\x00"
        )
        
        mock_socket.recv.return_value = response_data
        
        response = client.call("test.service", "test.method", b"test_data")
        
        assert response.is_success is False
        assert response.status == "7"
        assert response.message == "Permission denied"
    
    def test_call_not_connected(self):
        """Test call when not connected."""
        client = DirectBackendClient()
        client._socket = None
        
        response = client.call("test.service", "test.method", b"test_data")
        
        assert response.status == "14"  # UNAVAILABLE
        assert "Not connected" in response.message
    
    def test_call_cloudcode(self):
        """Test CloudCode service call."""
        client = DirectBackendClient()
        client._socket = Mock()
        
        # Mock response
        mock_response = GrpcResponse(status="0", message="OK")
        
        with patch.object(client, 'call', return_value=mock_response):
            response = client.call_cloudcode(
                "GetUserStatus", 
                b"test_data", 
                "test_token", 
                "test_csrf"
            )
            
            assert response == mock_response
            client.call.assert_called_once_with(
                "google.internal.cloud.code.v1internal.CloudCode",
                "GetUserStatus",
                b"test_data",
                {
                    "Authorization": "Bearer test_token",
                    "x-codeium-csrf-token": "test_csrf"
                }
            )
    
    def test_cloudcode_methods(self):
        """Test CloudCode convenience methods."""
        client = DirectBackendClient()
        client._socket = Mock()
        
        mock_response = GrpcResponse(status="0", message="OK")
        
        with patch.object(client, 'call_cloudcode', return_value=mock_response):
            # Test various methods
            methods = [
                'get_user_status',
                'register_gdm_user',
                'generate_code',
                'complete_code',
                'generate_chat',
                'list_model_configs',
                'list_agents',
                'get_code_assist_settings',
                'set_code_assist_settings'
            ]
            
            for method in methods:
                if method in ['register_gdm_user', 'generate_code', 'complete_code', 'set_code_assist_settings']:
                    # Methods that take data
                    getattr(client, method)("test_token", b"test_data")
                else:
                    # Methods that don't take data
                    getattr(client, method)("test_token")
                
                client.call_cloudcode.assert_called()
    
    def test_test_connection(self):
        """Test connection test."""
        client = DirectBackendClient()
        
        # Test successful connection
        with patch.object(client, 'call_cloudcode') as mock_call:
            mock_response = GrpcResponse(status="0", message="OK")
            mock_call.return_value = mock_response
            
            result = client.test_connection("test_token")
            
            assert result is True
            mock_call.assert_called_once_with("GetUserStatus", b"", "test_token")
        
        # Test connection with auth error (still counts as success)
        with patch.object(client, 'call_cloudcode') as mock_call:
            mock_response = GrpcResponse(status="16", message="Unauthenticated")
            mock_call.return_value = mock_response
            
            result = client.test_connection("test_token")
            
            assert result is True
        
        # Test connection failure
        with patch.object(client, 'call_cloudcode') as mock_call:
            mock_call.side_effect = Exception("Network error")
            
            result = client.test_connection("test_token")
            
            assert result is False
    
    def test_context_manager(self):
        """Test context manager usage."""
        client = DirectBackendClient()
        
        with patch.object(client, 'connect') as mock_connect, \
             patch.object(client, 'disconnect') as mock_disconnect:
            
            with client:
                pass
            
            mock_connect.assert_called_once()
            mock_disconnect.assert_called_once()
    
    def test_all_cloudcode_endpoints(self):
        """Test all CloudCode endpoints are defined."""
        # Verify all expected endpoints are defined
        expected_endpoints = [
            "CompleteCode",
            "GenerateCode", 
            "GenerateChat",
            "InternalAtomicAgenticChat",
            "ListModelConfigs",
            "ListAgents",
            "ListExperiments",
            "ListRemoteRepositories",
            "GetCodeAssistGlobalUserSetting",
            "SetCodeAssistGlobalUserSetting",
            "FetchCodeCustomizationState",
            "LoadCodeAssist",
            "ListCloudAICompanionProjects",
            "MigrateDatabaseCode",
            "GetUserStatus",
            "RegisterGdmUser"
        ]
        
        for endpoint in expected_endpoints:
            assert endpoint in CLOUDCODE_ENDPOINTS
            assert CLOUDCODE_ENDPOINTS[endpoint].startswith("/google.internal.cloud.code.v1internal.CloudCode/")
    
    def test_http_response_parsing(self):
        """Test HTTP response parsing."""
        client = DirectBackendClient()
        
        # Test parsing valid response
        response_data = (
            b"HTTP/1.1 200 OK\r\n"
            b"Content-Type: application/grpc\r\n"
            b"grpc-status: 0\r\n"
            b"grpc-message: OK\r\n"
            b"Content-Length: 10\r\n"
            b"\r\n"
            b"\x00\x00\x00\x06data123"
        )
        
        response = client._parse_grpc_response(response_data)
        
        assert response.status == "0"
        assert response.message == "OK"
        assert response.data == b"data123"
    
    def test_http_response_parsing_invalid(self):
        """Test parsing invalid HTTP response."""
        client = DirectBackendClient()
        
        # Test malformed response
        response_data = b"invalid response"
        
        response = client._parse_grpc_response(response_data)
        
        assert response.status == "2"  # UNKNOWN
        assert "Parse error" in response.message

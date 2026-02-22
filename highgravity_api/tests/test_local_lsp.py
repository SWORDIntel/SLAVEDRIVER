"""Test local LSP server."""

import pytest
import json
import socket
import threading
import time
from unittest.mock import Mock, patch, MagicMock

from highgravity_api.local_lsp import (
    LocalLSPServer,
    LSPRequest,
    LSPResponse
)


class TestLSPRequest:
    """Test LSPRequest class."""
    
    def test_request_creation(self):
        """Test request creation."""
        request = LSPRequest(
            id="test_id",
            method="textDocument/completion",
            params={"textDocument": {"uri": "test.py"}},
            timestamp=time.time()
        )
        
        assert request.id == "test_id"
        assert request.method == "textDocument/completion"
        assert request.params == {"textDocument": {"uri": "test.py"}}
        assert request.timestamp > 0
    
    def test_request_notification(self):
        """Test notification request (no ID)."""
        request = LSPRequest(
            id=None,
            method="textDocument/didChange",
            params={"changes": []},
            timestamp=time.time()
        )
        
        assert request.id is None
        assert request.method == "textDocument/didChange"
    
    def test_request_to_dict(self):
        """Test request serialization."""
        request = LSPRequest(
            id="test_id",
            method="test_method",
            params={"param": "value"},
            timestamp=time.time()
        )
        
        data = request.to_dict()
        
        assert data["jsonrpc"] == "2.0"
        assert data["id"] == "test_id"
        assert data["method"] == "test_method"
        assert data["params"] == {"param": "value"}
    
    def test_notification_to_dict(self):
        """Test notification serialization."""
        request = LSPRequest(
            id=None,
            method="test_method",
            params={"param": "value"},
            timestamp=time.time()
        )
        
        data = request.to_dict()
        
        assert "id" not in data
        assert data["method"] == "test_method"


class TestLSPResponse:
    """Test LSPResponse class."""
    
    def test_response_creation(self):
        """Test response creation."""
        response = LSPResponse(
            id="test_id",
            result={"completions": []},
            error=None,
            timestamp=time.time()
        )
        
        assert response.id == "test_id"
        assert response.result == {"completions": []}
        assert response.error is None
        assert response.timestamp > 0
    
    def test_error_response(self):
        """Test error response."""
        response = LSPResponse(
            id="test_id",
            result=None,
            error={"code": -32601, "message": "Method not found"},
            timestamp=time.time()
        )
        
        assert response.id == "test_id"
        assert response.result is None
        assert response.error == {"code": -32601, "message": "Method not found"}
    
    def test_response_to_dict(self):
        """Test response serialization."""
        response = LSPResponse(
            id="test_id",
            result={"result": "success"},
            error=None,
            timestamp=time.time()
        )
        
        data = response.to_dict()
        
        assert data["jsonrpc"] == "2.0"
        assert data["id"] == "test_id"
        assert data["result"] == {"result": "success"}
        assert "error" not in data


class TestLocalLSPServer:
    """Test LocalLSPServer class."""
    
    def test_server_creation(self):
        """Test server creation."""
        server = LocalLSPServer()
        
        assert server.host == "127.0.0.1"
        assert server.port is None
        assert server._running is False
        assert server._server_thread is None
        assert len(server._request_handlers) > 0  # Default handlers registered
    
    def test_server_creation_custom(self):
        """Test server creation with custom parameters."""
        server = LocalLSPServer(
            host="192.168.1.100",
            port=43353
        )
        
        assert server.host == "192.168.1.100"
        assert server.port == 43353
    
    def test_default_handlers_registered(self):
        """Test default handlers are registered."""
        server = LocalLSPServer()
        
        expected_handlers = [
            'initialize',
            'initialized',
            'textDocument/completion',
            'textDocument/hover',
            'textDocument/definition',
            'textDocument/references',
            'textDocument/documentSymbol',
            'workspace/symbol',
            'shutdown',
            'exit',
            '$/alive',
            '$/cancelRequest'
        ]
        
        for handler in expected_handlers:
            assert handler in server._request_handlers
    
    def test_start_stop(self):
        """Test starting and stopping server."""
        server = LocalLSPServer()
        
        with patch('socket.socket') as mock_socket:
            mock_sock_instance = Mock()
            mock_socket.return_value = mock_sock_instance
            
            # Start server
            result = server.start(block=False)
            
            assert result is True
            assert server._running is True
            assert server.port is not None
            assert server._server_thread is not None
            
            # Stop server
            server.stop()
            
            assert server._running is False
            assert server._server_socket is None
    
    def test_auto_port_assignment(self):
        """Test automatic port assignment."""
        server = LocalLSPServer(port=None)
        
        with patch('socket.socket') as mock_socket:
            mock_sock_instance = Mock()
            mock_sock_instance.getsockname.return_value = (server.host, 43353)
            mock_socket.return_value = mock_sock_instance
            
            server.start(block=False)
            
            assert server.port == 43353
            
            server.stop()
    
    def test_get_endpoint(self):
        """Test getting server endpoint."""
        server = LocalLSPServer(host="127.0.0.1", port=43353)
        
        endpoint = server.get_endpoint()
        
        assert endpoint == "127.0.0.1:43353"
    
    def test_handle_initialize(self):
        """Test initialize request handling."""
        server = LocalLSPServer()
        
        request = LSPRequest(
            id="test_id",
            method="initialize",
            params={
                "processId": 12345,
                "clientInfo": {"name": "test_client"},
                "rootUri": None,
                "capabilities": {}
            },
            timestamp=time.time()
        )
        
        response = server._handle_initialize(request)
        
        assert response is not None
        assert response.id == "test_id"
        assert response.result is not None
        assert "capabilities" in response.result
        assert "serverInfo" in response.result
        assert response.error is None
    
    def test_handle_initialized(self):
        """Test initialized notification handling."""
        server = LocalLSPServer()
        
        request = LSPRequest(
            id=None,
            method="initialized",
            params={},
            timestamp=time.time()
        )
        
        response = server._handle_initialized(request)
        
        # Notifications don't get responses
        assert response is None
    
    def test_handle_completion(self):
        """Test completion request handling."""
        server = LocalLSPServer()
        
        request = LSPRequest(
            id="test_id",
            method="textDocument/completion",
            params={
                "textDocument": {"uri": "test.py"},
                "position": {"line": 0, "character": 0}
            },
            timestamp=time.time()
        )
        
        # Test without backend client
        response = server._handle_completion(request)
        
        assert response is not None
        assert response.id == "test_id"
        assert response.result == {"items": []}
        
        # Test with backend client
        mock_backend = Mock()
        mock_backend.complete_code.return_value = Mock(
            is_success=True,
            data=json.dumps({"completions": [{"text": "test"}]}).encode()
        )
        server.set_backend_client(mock_backend)
        
        response = server._handle_completion(request)
        
        assert response is not None
        assert response.result == {"items": [{"text": "test", "kind": 1, "detail": "", "documentation": "", "insertText": "test"}]}
    
    def test_handle_shutdown(self):
        """Test shutdown request handling."""
        server = LocalLSPServer()
        
        request = LSPRequest(
            id="test_id",
            method="shutdown",
            params={},
            timestamp=time.time()
        )
        
        response = server._handle_shutdown(request)
        
        assert response is not None
        assert response.id == "test_id"
        assert response.result is None
        assert response.error is None
    
    def test_handle_exit(self):
        """Test exit notification handling."""
        server = LocalLSPServer()
        
        request = LSPRequest(
            id=None,
            method="exit",
            params={},
            timestamp=time.time()
        )
        
        response = server._handle_exit(request)
        
        # Exit should stop server and return no response
        assert response is None
        assert server._running is False
    
    def test_handle_unknown_method(self):
        """Test handling unknown method."""
        server = LocalLSPServer()
        
        request = LSPRequest(
            id="test_id",
            method="unknown/method",
            params={},
            timestamp=time.time()
        )
        
        response = server._handle_request(request)
        
        assert response is not None
        assert response.id == "test_id"
        assert response.result is None
        assert response.error is not None
        assert response.error["code"] == -32601
        assert "Method not found" in response.error["message"]
    
    def test_custom_handler_registration(self):
        """Test custom handler registration."""
        server = LocalLSPServer()
        
        def custom_handler(request):
            return LSPResponse(
                id=request.id,
                result={"custom": "response"},
                error=None,
                timestamp=time.time()
            )
        
        # Register custom handler
        server.register_handler("custom/method", custom_handler)
        
        assert "custom/method" in server._request_handlers
        assert server._request_handlers["custom/method"] == custom_handler
        
        # Test custom handler
        request = LSPRequest(
            id="test_id",
            method="custom/method",
            params={},
            timestamp=time.time()
        )
        
        response = server._handle_request(request)
        
        assert response.result == {"custom": "response"}
        
        # Unregister handler
        server.unregister_handler("custom/method")
        
        assert "custom/method" not in server._request_handlers
    
    def test_handler_error(self):
        """Test handler error handling."""
        server = LocalLSPServer()
        
        def error_handler(request):
            raise Exception("Test error")
        
        server.register_handler("error/method", error_handler)
        
        request = LSPRequest(
            id="test_id",
            method="error/method",
            params={},
            timestamp=time.time()
        )
        
        response = server._handle_request(request)
        
        assert response.error is not None
        assert response.error["code"] == -32603
        assert "Internal error" in response.error["message"]
    
    def test_convert_completion_result(self):
        """Test completion result conversion."""
        server = LocalLSPServer()
        
        # Test with completions
        backend_result = {
            "completions": [
                {
                    "text": "test_completion",
                    "kind": 1,
                    "detail": "Test completion",
                    "documentation": "Test documentation",
                    "insertText": "test_insert"
                }
            ]
        }
        
        items = server._convert_completion_result(backend_result)
        
        assert len(items) == 1
        assert items[0]["label"] == "test_completion"
        assert items[0]["kind"] == 1
        assert items[0]["detail"] == "Test completion"
        assert items[0]["documentation"] == "Test documentation"
        assert items[0]["insertText"] == "test_insert"
        
        # Test without completions
        backend_result = {}
        items = server._convert_completion_result(backend_result)
        assert items == []
    
    def test_context_manager(self):
        """Test context manager usage."""
        server = LocalLSPServer()
        
        with patch.object(server, 'start') as mock_start, \
             patch.object(server, 'stop') as mock_stop:
            
            with server:
                pass
            
            mock_start.assert_called_once_with(block=False)
            mock_stop.assert_called_once()
    
    def test_message_parsing(self):
        """Test LSP message parsing."""
        server = LocalLSPServer()
        
        # Create mock socket
        mock_socket = Mock()
        
        # Test valid message
        message_data = json.dumps({"jsonrpc": "2.0", "id": "test", "method": "test"}).encode()
        header_data = f"Content-Length: {len(message_data)}\r\n\r\n".encode()
        
        mock_socket.recv.side_effect = [
            header_data,
            message_data
        ]
        
        result = server._read_lsp_message(mock_socket)
        
        assert result == message_data
    
    def test_message_sending(self):
        """Test LSP message sending."""
        server = LocalLSPServer()
        
        mock_socket = Mock()
        message = b'{"jsonrpc": "2.0", "id": "test", "result": {}}'
        
        server._send_lsp_message(mock_socket, message)
        
        expected_header = f"Content-Length: {len(message)}\r\n\r\n".encode()
        mock_socket.sendall.assert_called_once_with(expected_header + message)

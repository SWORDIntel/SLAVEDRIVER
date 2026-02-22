"""Test standalone API."""

import pytest
import json
import time
from unittest.mock import Mock, patch, MagicMock

from highgravity_api.standalone_api import StandaloneHighGravityAPI
from highgravity_api.standalone_config import StandaloneConfig, OAuthConfig
from highgravity_api.oauth_token_manager import TokenInfo
from highgravity_api.routing import RoutingProof
from highgravity_api.monitor import LimitStatus

from .conftest import MockBackendClient, MockLSPServer


class TestStandaloneHighGravityAPI:
    """Test StandaloneHighGravityAPI class."""
    
    def test_api_creation_with_config(self, mock_standalone_config):
        """Test API creation with config."""
        api = StandaloneHighGravityAPI(config=mock_standalone_config)
        
        assert api.config == mock_standalone_config
        assert api._connected is False
        assert api._current_token is None
    
    def test_api_creation_with_token(self):
        """Test API creation with token."""
        token = "ya29.test_token_123"
        api = StandaloneHighGravityAPI(
            oauth_token=token,
            backend_host="test.example.com",
            auto_acquire_token=False
        )
        
        assert api.config.oauth_token == token
        assert api.config.auto_acquire_token is False
        assert api.config.backend_host == "test.example.com"
    
    def test_api_creation_default(self):
        """Test API creation with defaults."""
        api = StandaloneHighGravityAPI()
        
        assert api.config.backend_host == "daily-cloudcode-pa.googleapis.com"
        assert api.config.backend_port == 443
        assert api.config.auto_acquire_token is True
        assert api.config.use_tls is True
    
    @patch('highgravity_api.standalone_api.OAuthTokenManager')
    @patch('highgravity_api.standalone_api.DirectBackendClient')
    @patch('highgravity_api.standalone_api.LocalLSPServer')
    def test_connect_success(self, mock_lsp, mock_backend, mock_oauth_manager, mock_standalone_config):
        """Test successful connection."""
        # Setup mocks
        mock_oauth_instance = Mock()
        mock_oauth_instance.get_token.return_value = "test_token"
        mock_oauth_manager.return_value = mock_oauth_instance
        
        mock_backend_instance = Mock()
        mock_backend_instance.connect.return_value = True
        mock_backend.return_value = mock_backend_instance
        
        mock_lsp_instance = Mock()
        mock_lsp_instance.start.return_value = True
        mock_lsp_instance.port = 43353
        mock_lsp.return_value = mock_lsp_instance
        
        # Create API and connect
        api = StandaloneHighGravityAPI(config=mock_standalone_config)
        result = api.connect()
        
        assert result is True
        assert api._connected is True
        assert api._current_token == "test_token"
        
        # Verify initialization
        mock_oauth_manager.assert_called_once()
        mock_backend_instance.connect.assert_called_once()
        mock_lsp_instance.start.assert_called_once()
    
    def test_connect_no_token(self, mock_standalone_config):
        """Test connection failure without token."""
        with patch('highgravity_api.standalone_api.OAuthTokenManager') as mock_oauth_manager:
            mock_oauth_instance = Mock()
            mock_oauth_instance.get_token.return_value = None
            mock_oauth_manager.return_value = mock_oauth_instance
            
            api = StandaloneHighGravityAPI(config=mock_standalone_config)
            
            with pytest.raises(ConnectionError, match="Failed to obtain OAuth token"):
                api.connect()
    
    def test_connect_backend_failure(self, mock_standalone_config):
        """Test connection failure with backend."""
        with patch('highgravity_api.standalone_api.OAuthTokenManager') as mock_oauth_manager, \
             patch('highgravity_api.standalone_api.DirectBackendClient') as mock_backend:
            
            mock_oauth_instance = Mock()
            mock_oauth_instance.get_token.return_value = "test_token"
            mock_oauth_manager.return_value = mock_oauth_instance
            
            mock_backend_instance = Mock()
            mock_backend_instance.connect.return_value = False
            mock_backend.return_value = mock_backend_instance
            
            api = StandaloneHighGravityAPI(config=mock_standalone_config)
            
            with pytest.raises(ConnectionError, match="Failed to connect to backend"):
                api.connect()
    
    def test_disconnect(self, mock_standalone_config):
        """Test disconnection."""
        api = StandaloneHighGravityAPI(config=mock_standalone_config)
        
        # Setup mocks
        api._backend_client = Mock()
        api._lsp_server = Mock()
        api._telemetry = Mock()
        api._limit_monitor = Mock()
        api._connected = True
        
        # Disconnect
        api.disconnect()
        
        assert api._connected is False
        api._lsp_server.stop.assert_called_once()
        api._backend_client.disconnect.assert_called_once()
    
    def test_lsp_call_success(self, mock_standalone_config):
        """Test successful LSP call."""
        api = StandaloneHighGravityAPI(config=mock_standalone_config)
        
        # Setup mocks
        api._connected = True
        api._lsp_server = Mock()
        api._lsp_server.host = "127.0.0.1"
        api._lsp_server.port = 43353
        api._telemetry = Mock()
        api._evasion = Mock()
        api._evasion.prepare_request.return_value = ("test_method", {"param": "value"}, "context")
        api._evasion._enabled = {"jitter": True}
        
        # Mock socket communication
        mock_response = {
            "jsonrpc": "2.0",
            "id": "test_id",
            "result": {"completions": []}
        }
        
        with patch('socket.socket') as mock_socket:
            mock_sock_instance = Mock()
            mock_socket.return_value = mock_sock_instance
            
            # Mock recv for headers and body
            mock_sock_instance.recv.side_effect = [
                b"Content-Length: 50\r\n\r\n",
                json.dumps(mock_response).encode()
            ]
            
            response = api.lsp_call("textDocument/completion", {"textDocument": {"uri": "test.py"}})
            
            assert response == mock_response
            api._telemetry.capture_request.assert_called_once()
            api._telemetry.capture_response.assert_called_once()
    
    def test_lsp_call_not_connected(self, mock_standalone_config):
        """Test LSP call when not connected."""
        api = StandaloneHighGravityAPI(config=mock_standalone_config)
        api._connected = False
        
        with pytest.raises(RuntimeError, match="Not connected"):
            api.lsp_call("test_method", {})
    
    def test_backend_call_success(self, mock_standalone_config):
        """Test successful backend call."""
        api = StandaloneHighGravityAPI(config=mock_standalone_config)
        
        # Setup mocks
        api._connected = True
        api._backend_client = Mock()
        api._current_token = "test_token"
        
        mock_response = Mock()
        mock_response.status = "0"
        mock_response.status_text = "OK"
        mock_response.is_success = True
        api._backend_client.call.return_value = mock_response
        
        response = api.backend_call("test_service", "test_method", b"test_data")
        
        assert response == mock_response
        api._backend_client.call.assert_called_once_with(
            "test_service", 
            "test_method", 
            b"test_data",
            {"Authorization": "Bearer test_token"}
        )
    
    def test_backend_call_not_connected(self, mock_standalone_config):
        """Test backend call when not connected."""
        api = StandaloneHighGravityAPI(config=mock_standalone_config)
        api._connected = False
        
        with pytest.raises(RuntimeError, match="Not connected"):
            api.backend_call("test_service", "test_method")
    
    def test_get_routing_proof(self, mock_standalone_config):
        """Test routing proof generation."""
        api = StandaloneHighGravityAPI(config=mock_standalone_config)
        
        # Setup mock router
        api._router = Mock()
        mock_proof = Mock(spec=RoutingProof)
        mock_proof.proof_id = "test_proof_id"
        mock_proof.total_latency_ms = 50.0
        mock_proof.hops = []
        mock_proof.routing_chain = ["client", "lsp", "backend"]
        api._router.get_routing_proof.return_value = mock_proof
        
        proof = api.get_routing_proof("test_method", {"param": "value"})
        
        assert proof == mock_proof
        api._router.get_routing_proof.assert_called_once_with("test_method", {"param": "value"})
    
    def test_get_status(self, mock_standalone_config):
        """Test status retrieval."""
        api = StandaloneHighGravityAPI(config=mock_standalone_config)
        
        # Setup mocks
        api._connected = True
        api._lsp_server = Mock()
        api._lsp_server.get_endpoint.return_value = "127.0.0.1:43353"
        api._evasion = Mock()
        api._evasion.get_status.return_value = {"tactics_enabled": {"jitter": True}}
        api._telemetry = Mock()
        api._telemetry.get_stats.return_value = {"requests": 10}
        api._limit_monitor = Mock()
        api._limit_monitor.get_stats.return_value = {"tier": "pro"}
        api._current_token = "test_token"
        
        status = api.get_status()
        
        assert status["connected"] is True
        assert status["lsp_endpoint"] == "127.0.0.1:43353"
        assert status["has_token"] is True
        assert "evasion" in status
        assert "telemetry" in status
        assert "limits" in status
    
    def test_acquire_token(self, mock_standalone_config):
        """Test manual token acquisition."""
        api = StandaloneHighGravityAPI(config=mock_standalone_config)
        
        # Setup mock OAuth manager
        api._oauth_manager = Mock()
        api._oauth_manager.get_token.return_value = "new_token"
        
        result = api.acquire_token()
        
        assert result is True
        assert api._current_token == "new_token"
        assert api.config.oauth_token == "new_token"
    
    def test_acquire_token_failure(self, mock_standalone_config):
        """Test failed token acquisition."""
        api = StandaloneHighGravityAPI(config=mock_standalone_config)
        
        # Setup mock OAuth manager
        api._oauth_manager = Mock()
        api._oauth_manager.get_token.return_value = None
        
        result = api.acquire_token()
        
        assert result is False
        assert api._current_token is None
    
    def test_revoke_token(self, mock_standalone_config):
        """Test token revocation."""
        api = StandaloneHighGravityAPI(config=mock_standalone_config)
        
        # Setup mock OAuth manager
        api._oauth_manager = Mock()
        api._oauth_manager.revoke_token.return_value = True
        api._current_token = "test_token"
        
        result = api.revoke_token()
        
        assert result is True
        assert api._current_token is None
        assert api.config.oauth_token is None
    
    def test_context_manager(self, mock_standalone_config):
        """Test context manager usage."""
        api = StandaloneHighGravityAPI(config=mock_standalone_config)
        
        with patch.object(api, 'connect') as mock_connect, \
             patch.object(api, 'disconnect') as mock_disconnect:
            
            with api:
                pass
            
            mock_connect.assert_called_once()
            mock_disconnect.assert_called_once()


class TestStandaloneRoutingManager:
    """Test StandaloneRoutingManager class."""
    
    def test_routing_proof_generation(self):
        """Test routing proof generation."""
        from highgravity_api.standalone_api import StandaloneRoutingManager
        
        # Create mocks
        mock_backend = Mock()
        mock_lsp = Mock()
        mock_lsp.get_endpoint.return_value = "127.0.0.1:43353"
        
        # Mock backend response
        mock_response = Mock()
        mock_response.status = "0"
        mock_response.status_text = "OK"
        mock_response.is_success = True
        mock_backend.get_user_status.return_value = mock_response
        
        router = StandaloneRoutingManager(
            backend_client=mock_backend,
            lsp_server=mock_lsp,
            oauth_token="test_token",
            csrf_token="test_csrf"
        )
        
        proof = router.get_routing_proof("test_method", {"param": "value"})
        
        assert isinstance(proof, RoutingProof)
        assert proof.command == "test_method"
        assert proof.params == {"param": "value"}
        assert len(proof.hops) > 0
        assert len(proof.routing_chain) > 0
        assert proof.total_latency_ms >= 0
        
        # Check hop types
        hop_types = [hop.hop_type for hop in proof.hops]
        assert "client" in hop_types
        assert "lsp_server" in hop_types
        assert "backend" in hop_types

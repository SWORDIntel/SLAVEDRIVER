"""Integration tests for HIGHGRAVITY API."""

import pytest
import time
import tempfile
import os
from unittest.mock import Mock, patch, MagicMock

from highgravity_api import (
    HighGravityAPI,
    StandaloneHighGravityAPI,
    StandaloneConfig,
    OAuthConfig,
    EvasionConfig,
    TelemetryConfig,
    MonitorConfig
)
from highgravity_api.oauth_token_manager import TokenInfo
from highgravity_api.routing import RoutingProof
from highgravity_api.monitor import LimitStatus

from .conftest import MockBackendClient, MockLSPServer, create_mock_api


class TestStandaloneAPIIntegration:
    """Integration tests for StandaloneHighGravityAPI."""
    
    def test_full_workflow(self, temp_dir):
        """Test complete API workflow."""
        # Create config
        oauth_config = OAuthConfig(
            token_file=os.path.join(temp_dir, "integration_tokens.json")
        )
        
        config = StandaloneConfig(
            backend_host="test.example.com",
            auto_acquire_token=False,
            oauth_token="test_integration_token",
            oauth=oauth_config,
            enable_evasion=True,
            enable_telemetry=True,
            enable_limit_monitoring=True
        )
        
        # Mock all external dependencies
        with patch('highgravity_api.standalone_api.OAuthTokenManager') as mock_oauth_manager, \
             patch('highgravity_api.standalone_api.DirectBackendClient', MockBackendClient), \
             patch('highgravity_api.standalone_api.LocalLSPServer', MockLSPServer):
            
            # Setup OAuth manager mock
            mock_oauth_instance = Mock()
            mock_oauth_instance.get_token.return_value = "test_integration_token"
            mock_oauth_manager.return_value = mock_oauth_instance
            
            # Create and connect API
            api = StandaloneHighGravityAPI(config=config)
            
            # Test connection
            result = api.connect()
            assert result is True
            assert api._connected is True
            
            # Test status
            status = api.get_status()
            assert status["connected"] is True
            assert status["has_token"] is True
            assert "evasion" in status
            assert "telemetry" in status
            assert "limits" in status
            
            # Test LSP call
            with patch('socket.socket') as mock_socket:
                mock_sock_instance = Mock()
                mock_socket.return_value = mock_sock_instance
                
                # Mock response
                mock_response = {
                    "jsonrpc": "2.0",
                    "id": "test_id",
                    "result": {"completions": [{"text": "test"}]}
                }
                
                response_data = json.dumps(mock_response).encode()
                header_data = f"Content-Length: {len(response_data)}\r\n\r\n".encode()
                
                mock_sock_instance.recv.side_effect = [
                    header_data,
                    response_data
                ]
                
                lsp_response = api.lsp_call("textDocument/completion", {
                    "textDocument": {"uri": "test.py"},
                    "position": {"line": 0, "character": 0}
                })
                
                assert lsp_response == mock_response
            
            # Test backend call
            backend_response = api.backend_call(
                service="test.service",
                method="test_method",
                body=b"test_data"
            )
            
            assert backend_response is not None
            assert backend_response.status == "0"
            
            # Test routing proof
            proof = api.get_routing_proof("test_method", {"param": "value"})
            assert isinstance(proof, RoutingProof)
            assert proof.command == "test_method"
            assert len(proof.hops) > 0
            
            # Test disconnection
            api.disconnect()
            assert api._connected is False
    
    def test_context_manager_integration(self, temp_dir):
        """Test context manager integration."""
        config = StandaloneConfig(
            backend_host="test.example.com",
            auto_acquire_token=False,
            oauth_token="test_token"
        )
        
        with patch('highgravity_api.standalone_api.OAuthTokenManager') as mock_oauth_manager, \
             patch('highgravity_api.standalone_api.DirectBackendClient', MockBackendClient), \
             patch('highgravity_api.standalone_api.LocalLSPServer', MockLSPServer):
            
            mock_oauth_instance = Mock()
            mock_oauth_instance.get_token.return_value = "test_token"
            mock_oauth_manager.return_value = mock_oauth_instance
            
            with StandaloneHighGravityAPI(config=config) as api:
                assert api._connected is True
                assert api.config.oauth_token == "test_token"
            
            # Should be disconnected after context
            assert api._connected is False
    
    def test_evasion_integration(self, temp_dir):
        """Test evasion engine integration."""
        config = StandaloneConfig(
            backend_host="test.example.com",
            auto_acquire_token=False,
            oauth_token="test_token",
            enable_evasion=True,
            evasion=EvasionConfig(
                jitter_enabled=True,
                jitter_strategy="poisson",
                load_balancing_enabled=True,
                connection_pool_size=3
            )
        )
        
        api = create_mock_api()
        api.config = config
        
        # Initialize evasion engine
        from highgravity_api.evasion import EvasionEngine
        api._evasion = EvasionEngine(config.evasion.to_dict())
        
        # Test evasion status
        evasion_status = api._evasion.get_status()
        assert evasion_status["tactics_enabled"]["jitter"] is True
        assert evasion_status["tactics_enabled"]["load_balancing"] is True
    
    def test_telemetry_integration(self, temp_dir):
        """Test telemetry system integration."""
        config = StandaloneConfig(
            backend_host="test.example.com",
            auto_acquire_token=False,
            oauth_token="test_token",
            enable_telemetry=True,
            telemetry=TelemetryConfig(
                max_events=100,
                real_time_streaming=True
            )
        )
        
        api = create_mock_api()
        api.config = config
        
        # Initialize telemetry
        from highgravity_api.telemetry import TelemetrySystem
        api._telemetry = TelemetrySystem(config.telemetry.to_dict())
        api._telemetry.start()
        
        # Test event capture
        api._telemetry.capture_request(
            method="test_method",
            params={"test": "param"},
            connection_id="test_conn",
            evasion_tactics=["jitter"]
        )
        
        api._telemetry.capture_response(
            method="test_method",
            response={"result": "success"},
            latency_ms=50.0,
            connection_id="test_conn"
        )
        
        # Test stats
        stats = api._telemetry.get_stats()
        assert stats["requests"] == 1
        assert stats["responses"] == 1
        assert stats["avg_latency_ms"] == 50.0
        
        api._telemetry.stop()
    
    def test_limit_monitoring_integration(self, temp_dir):
        """Test limit monitoring integration."""
        config = StandaloneConfig(
            backend_host="test.example.com",
            auto_acquire_token=False,
            oauth_token="test_token",
            enable_limit_monitoring=True,
            monitoring=MonitorConfig(
                check_interval=30,
                warning_threshold=0.8
            )
        )
        
        api = create_mock_api()
        api.config = config
        
        # Initialize limit monitor
        from highgravity_api.monitor import LimitMonitor
        api._limit_monitor = LimitMonitor(config.monitoring.to_dict())
        
        # Mock limit check
        def mock_check():
            return LimitStatus(
                tier="pro",
                total=100000,
                used=10000,
                remaining=90000
            )
        
        api._limit_monitor.start(mock_check)
        
        # Test status check
        status = api._limit_monitor.check()
        assert status.tier == "pro"
        assert status.percent_used == 10.0
        
        api._limit_monitor.stop()
    
    def test_oauth_integration(self, temp_dir):
        """Test OAuth token manager integration."""
        token_file = os.path.join(temp_dir, "oauth_integration.json")
        
        oauth_config = OAuthConfig(
            client_id="test_client_id",
            token_file=token_file
        )
        
        config = StandaloneConfig(
            backend_host="test.example.com",
            auto_acquire_token=True,
            oauth=oauth_config
        )
        
        with patch('highgravity_api.standalone_api.OAuthTokenManager') as mock_oauth_manager:
            mock_oauth_instance = Mock()
            mock_oauth_instance.get_token.return_value = "oauth_test_token"
            mock_oauth_instance.is_token_valid.return_value = True
            mock_oauth_manager.return_value = mock_oauth_instance
            
            api = StandaloneHighGravityAPI(config=config)
            
            # Test token acquisition
            token = api._get_oauth_token()
            assert token == "oauth_test_token"
            
            # Test manual token acquisition
            result = api.acquire_token()
            assert result is True
            assert api._current_token == "oauth_test_token"
            
            # Test token revocation
            mock_oauth_instance.revoke_token.return_value = True
            result = api.revoke_token()
            assert result is True
            assert api._current_token is None
    
    def test_error_handling_integration(self, temp_dir):
        """Test error handling integration."""
        config = StandaloneConfig(
            backend_host="invalid.example.com",
            auto_acquire_token=False,
            oauth_token="test_token"
        )
        
        with patch('highgravity_api.standalone_api.OAuthTokenManager') as mock_oauth_manager, \
             patch('highgravity_api.standalone_api.DirectBackendClient') as mock_backend:
            
            mock_oauth_instance = Mock()
            mock_oauth_instance.get_token.return_value = "test_token"
            mock_oauth_manager.return_value = mock_oauth_instance
            
            # Mock backend connection failure
            mock_backend_instance = Mock()
            mock_backend_instance.connect.return_value = False
            mock_backend.return_value = mock_backend_instance
            
            api = StandaloneHighGravityAPI(config=config)
            
            # Should raise ConnectionError
            with pytest.raises(ConnectionError):
                api.connect()
            
            assert api._connected is False
    
    def test_configuration_integration(self, temp_dir):
        """Test configuration integration."""
        config_file = os.path.join(temp_dir, "integration_config.json")
        
        # Create and save config
        config = StandaloneConfig(
            backend_host="config.example.com",
            backend_port=8080,
            auto_acquire_token=False,
            oauth_token="config_token",
            enable_evasion=True,
            enable_telemetry=True,
            enable_limit_monitoring=True
        )
        
        config.save(config_file)
        
        # Load config
        loaded_config = StandaloneConfig.load(config_file)
        
        assert loaded_config.backend_host == "config.example.com"
        assert loaded_config.backend_port == 8080
        assert loaded_config.oauth_token == "config_token"
        assert loaded_config.enable_evasion is True
        assert loaded_config.enable_telemetry is True
        assert loaded_config.enable_limit_monitoring is True
        
        # Test API with loaded config
        api = StandaloneHighGravityAPI(config=loaded_config)
        assert api.config.backend_host == "config.example.com"
        assert api.config.oauth_token == "config_token"
    
    def test_environment_variables_integration(self, temp_dir):
        """Test environment variable integration."""
        # Set environment variables
        os.environ['HIGHGRAVITY_BACKEND_HOST'] = "env.example.com"
        os.environ['HIGHGRAVITY_BACKEND_PORT'] = "9090"
        os.environ['HIGHGRAVITY_OAUTH_TOKEN'] = "env_token"
        os.environ['HIGHGRAVITY_AUTO_ACQUIRE_TOKEN'] = "false"
        os.environ['HIGHGRAVITY_TOKEN_STORAGE'] = os.path.join(temp_dir, "env_tokens.json")
        
        try:
            # Load from environment
            config = StandaloneConfig.from_env_vars()
            
            assert config.backend_host == "env.example.com"
            assert config.backend_port == 9090
            assert config.oauth_token == "env_token"
            assert config.auto_acquire_token is False
            assert config.token_storage_file == os.path.join(temp_dir, "env_tokens.json")
            
            # Test API with env config
            api = StandaloneHighGravityAPI(config=config)
            assert api.config.backend_host == "env.example.com"
            assert api.config.oauth_token == "env_token"
            
        finally:
            # Clean up environment
            for key in ['HIGHGRAVITY_BACKEND_HOST', 'HIGHGRAVITY_BACKEND_PORT', 
                        'HIGHGRAVITY_OAUTH_TOKEN', 'HIGHGRAVITY_AUTO_ACQUIRE_TOKEN',
                        'HIGHGRAVITY_TOKEN_STORAGE']:
                if key in os.environ:
                    del os.environ[key]


class TestEndToEndScenarios:
    """End-to-end scenario tests."""
    
    def test_standalone_vs_regular_api_compatibility(self):
        """Test standalone API compatibility with regular API."""
        # This test ensures the standalone API provides the same interface
        # as the regular API for common operations
        
        # Test that both APIs have the same methods
        regular_methods = dir(HighGravityAPI)
        standalone_methods = dir(StandaloneHighGravityAPI)
        
        # Check for common API methods
        common_methods = [
            'connect',
            'disconnect',
            'lsp_call',
            'get_routing_proof',
            'get_status'
        ]
        
        for method in common_methods:
            assert method in regular_methods, f"Regular API missing {method}"
            assert method in standalone_methods, f"Standalone API missing {method}"
    
    def test_feature_parity(self):
        """Test feature parity between regular and standalone APIs."""
        # Test that both APIs support the same core features
        
        regular_features = {
            'evasion': hasattr(HighGravityAPI, '_evasion'),
            'telemetry': hasattr(HighGravityAPI, '_telemetry'),
            'monitoring': hasattr(HighGravityAPI, '_limit_monitor'),
            'routing': hasattr(HighGravityAPI, '_router')
        }
        
        standalone_features = {
            'evasion': hasattr(StandaloneHighGravityAPI, '_evasion'),
            'telemetry': hasattr(StandaloneHighGravityAPI, '_telemetry'),
            'monitoring': hasattr(StandaloneHighGravityAPI, '_limit_monitor'),
            'routing': hasattr(StandaloneHighGravityAPI, '_router')
        }
        
        assert regular_features == standalone_features, "Feature parity mismatch"
    
    def test_configuration_compatibility(self):
        """Test configuration compatibility."""
        # Test that configuration classes are compatible
        
        from highgravity_api.config import APIConfig, EvasionConfig, TelemetryConfig, MonitorConfig
        from highgravity_api.standalone_config import StandaloneConfig, OAuthConfig
        
        # Test that standalone config includes all regular config options
        regular_config = APIConfig()
        standalone_config = StandaloneConfig()
        
        # Check that evasion configs are compatible
        assert isinstance(standalone_config.evasion, EvasionConfig)
        assert isinstance(standalone_config.telemetry, TelemetryConfig)
        assert isinstance(standalone_config.monitoring, MonitorConfig)
        
        # Check that standalone config has additional OAuth features
        assert hasattr(standalone_config, 'oauth')
        assert isinstance(standalone_config.oauth, OAuthConfig)


# Import json for response data
import json

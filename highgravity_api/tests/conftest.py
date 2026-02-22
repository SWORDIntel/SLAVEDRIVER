"""Test configuration and fixtures for HIGHGRAVITY API."""

import pytest
import tempfile
import shutil
import os
from unittest.mock import Mock, patch
from typing import Dict, Any

from highgravity_api import (
    HighGravityAPI, 
    StandaloneHighGravityAPI,
    StandaloneConfig,
    OAuthConfig,
    EvasionConfig,
    TelemetryConfig,
    MonitorConfig
)


@pytest.fixture
def temp_dir():
    """Create temporary directory for tests."""
    temp_path = tempfile.mkdtemp()
    yield temp_path
    shutil.rmtree(temp_path)


@pytest.fixture
def mock_oauth_config(temp_dir):
    """Create OAuth config for testing."""
    return OAuthConfig(
        client_id="test_client_id",
        client_secret="test_client_secret",
        scopes=["openid", "email", "profile"],
        redirect_uri="http://localhost:8080/callback",
        token_file=os.path.join(temp_dir, "test_tokens.json")
    )


@pytest.fixture
def mock_standalone_config(temp_dir, mock_oauth_config):
    """Create standalone config for testing."""
    return StandaloneConfig(
        backend_host="test.example.com",
        backend_port=443,
        use_tls=True,
        oauth_token="test_token_123",
        csrf_token="test_csrf_123",
        auto_acquire_token=False,
        oauth=mock_oauth_config,
        lsp_port=43353,
        lsp_host="127.0.0.1",
        enable_routing_proof=True,
        enable_telemetry=True,
        enable_limit_monitoring=True,
        enable_evasion=True,
        token_storage_file=os.path.join(temp_dir, "test_storage.json")
    )


@pytest.fixture
def mock_evasion_config():
    """Create evasion config for testing."""
    return EvasionConfig(
        jitter_enabled=True,
        jitter_strategy="adaptive",
        jitter_base_ms=10,
        jitter_max_ms=100,
        load_balancing_enabled=True,
        connection_pool_size=5,
        traffic_shaping_enabled=True,
        traffic_shape_strategy="token_bucket",
        traffic_shape_rate=10.0,
        camouflage_enabled=True,
        camouflage_strategy="user_agent_rotation",
        session_rotation_enabled=True,
        session_rotation_interval=300,
        throttle_adaptive_enabled=True,
        throttle_detection_window=60
    )


@pytest.fixture
def mock_telemetry_config():
    """Create telemetry config for testing."""
    return TelemetryConfig(
        enabled=True,
        capture_requests=True,
        capture_responses=True,
        capture_errors=True,
        max_events=1000,
        export_format="json",
        export_path=None,
        real_time_streaming=True,
        method_breakdown=True,
        latency_histogram=True
    )


@pytest.fixture
def mock_monitor_config():
    """Create monitor config for testing."""
    return MonitorConfig(
        enabled=True,
        check_interval=30,
        warning_threshold=0.8,
        critical_threshold=0.95,
        prediction_window=300,
        alert_callbacks=None,
        history_size=100
    )


@pytest.fixture
def mock_backend_response():
    """Create mock backend response."""
    mock_response = Mock()
    mock_response.status = "0"
    mock_response.status_text = "OK"
    mock_response.is_success = True
    mock_response.message = "Success"
    mock_response.data = b'{"status": "ok", "user": "test"}'
    mock_response.headers = {"content-type": "application/json"}
    return mock_response


@pytest.fixture
def mock_lsp_response():
    """Create mock LSP response."""
    return {
        "jsonrpc": "2.0",
        "id": "test_id",
        "result": {
            "capabilities": {
                "textDocumentSync": 1,
                "completionProvider": {"resolveProvider": False}
            }
        }
    }


@pytest.fixture
def mock_token_info():
    """Create mock token info."""
    from highgravity_api.oauth_token_manager import TokenInfo
    import time
    
    return TokenInfo(
        access_token="ya29.test_token_123456789",
        token_type="Bearer",
        expires_in=3600,
        refresh_token="refresh_token_123",
        scope="openid email profile",
        id_token="id_token_123",
        obtained_at=time.time()
    )


class MockBackendClient:
    """Mock backend client for testing."""
    
    def __init__(self, host="test.example.com", port=443, use_tls=True):
        self.host = host
        self.port = port
        self.use_tls = use_tls
        self._connected = False
        self._responses = {}
    
    def connect(self, timeout=10.0):
        """Mock connect."""
        self._connected = True
        return True
    
    def disconnect(self):
        """Mock disconnect."""
        self._connected = False
    
    def is_connected(self):
        """Check if connected."""
        return self._connected
    
    def call(self, service, method, body=b"", headers=None):
        """Mock call."""
        key = f"{service}.{method}"
        if key in self._responses:
            return self._responses[key]
        
        # Default mock response
        mock_response = Mock()
        mock_response.status = "0"
        mock_response.status_text = "OK"
        mock_response.is_success = True
        mock_response.message = "Success"
        mock_response.data = b'{"mock": "response"}'
        mock_response.headers = {}
        return mock_response
    
    def set_response(self, service, method, response):
        """Set custom response for testing."""
        key = f"{service}.{method}"
        self._responses[key] = response


class MockLSPServer:
    """Mock LSP server for testing."""
    
    def __init__(self, host="127.0.0.1", port=None):
        self.host = host
        self.port = port or 43353
        self._running = False
        self._responses = {}
    
    def start(self, block=False):
        """Mock start."""
        self._running = True
        return True
    
    def stop(self):
        """Mock stop."""
        self._running = False
    
    def is_running(self):
        """Check if running."""
        return self._running
    
    def get_endpoint(self):
        """Get endpoint."""
        return f"{self.host}:{self.port}"
    
    def set_response(self, method, response):
        """Set custom response for testing."""
        self._responses[method] = response


@pytest.fixture
def mock_backend_client():
    """Create mock backend client."""
    return MockBackendClient()


@pytest.fixture
def mock_lsp_server():
    """Create mock LSP server."""
    return MockLSPServer()


# Test utilities
def create_mock_api():
    """Create mock API for testing."""
    config = StandaloneConfig(
        backend_host="test.example.com",
        auto_acquire_token=False,
        oauth_token="test_token"
    )
    
    with patch('highgravity_api.standalone_api.DirectBackendClient', MockBackendClient), \
         patch('highgravity_api.standalone_api.LocalLSPServer', MockLSPServer):
        api = StandaloneHighGravityAPI(config=config)
        return api


def assert_valid_routing_proof(proof):
    """Assert routing proof is valid."""
    assert proof.proof_id is not None
    assert proof.command is not None
    assert proof.start_time > 0
    assert len(proof.hops) > 0
    assert len(proof.routing_chain) > 0
    assert proof.total_latency_ms >= 0
    
    # Check each hop
    for hop in proof.hops:
        assert hop.hop_type is not None
        assert hop.hop_id is not None
        assert hop.latency_ms >= 0


def assert_valid_telemetry_event(event):
    """Assert telemetry event is valid."""
    assert event.event_type is not None
    assert event.timestamp > 0
    assert event.method is not None
    assert event.connection_id is not None


def assert_valid_limit_status(status):
    """Assert limit status is valid."""
    assert status.tier is not None
    assert status.total >= 0
    assert status.used >= 0
    assert status.remaining >= 0
    assert 0 <= status.percent_used <= 100

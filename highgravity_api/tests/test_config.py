"""Test configuration module."""

import pytest
import json
import tempfile
import os
from highgravity_api.config import (
    APIConfig, 
    EvasionConfig, 
    TelemetryConfig, 
    MonitorConfig
)


class TestEvasionConfig:
    """Test EvasionConfig class."""
    
    def test_default_config(self):
        """Test default configuration."""
        config = EvasionConfig()
        
        assert config.jitter_enabled is True
        assert config.jitter_strategy == "adaptive"
        assert config.jitter_base_ms == 10
        assert config.jitter_max_ms == 100
        assert config.load_balancing_enabled is True
        assert config.connection_pool_size == 5
        assert config.traffic_shaping_enabled is True
        assert config.traffic_shape_strategy == "token_bucket"
        assert config.traffic_shape_rate == 10.0
        assert config.camouflage_enabled is True
        assert config.camouflage_strategy == "user_agent_rotation"
        assert config.session_rotation_enabled is True
        assert config.session_rotation_interval == 300
        assert config.throttle_adaptive_enabled is True
        assert config.throttle_detection_window == 60
    
    def test_custom_config(self):
        """Test custom configuration."""
        config = EvasionConfig(
            jitter_enabled=False,
            jitter_strategy="poisson",
            jitter_base_ms=20,
            jitter_max_ms=200,
            connection_pool_size=10
        )
        
        assert config.jitter_enabled is False
        assert config.jitter_strategy == "poisson"
        assert config.jitter_base_ms == 20
        assert config.jitter_max_ms == 200
        assert config.connection_pool_size == 10
    
    def test_to_dict(self):
        """Test serialization to dictionary."""
        config = EvasionConfig()
        data = config.to_dict()
        
        assert isinstance(data, dict)
        assert "jitter_enabled" in data
        assert "jitter_strategy" in data
        assert data["jitter_enabled"] is True
        assert data["jitter_strategy"] == "adaptive"
    
    def test_from_dict(self):
        """Test deserialization from dictionary."""
        data = {
            "jitter_enabled": False,
            "jitter_strategy": "poisson",
            "jitter_base_ms": 50,
            "connection_pool_size": 15
        }
        
        config = EvasionConfig.from_dict(data)
        
        assert config.jitter_enabled is False
        assert config.jitter_strategy == "poisson"
        assert config.jitter_base_ms == 50
        assert config.connection_pool_size == 15
    
    def test_json_serialization(self):
        """Test JSON serialization."""
        config = EvasionConfig()
        
        # To JSON
        json_str = config.to_json()
        assert isinstance(json_str, str)
        
        # From JSON
        loaded_config = EvasionConfig.from_json(json_str)
        assert loaded_config.jitter_enabled == config.jitter_enabled
        assert loaded_config.jitter_strategy == config.jitter_strategy


class TestTelemetryConfig:
    """Test TelemetryConfig class."""
    
    def test_default_config(self):
        """Test default configuration."""
        config = TelemetryConfig()
        
        assert config.enabled is True
        assert config.capture_requests is True
        assert config.capture_responses is True
        assert config.capture_errors is True
        assert config.max_events == 1000
        assert config.export_format == "json"
        assert config.export_path is None
        assert config.real_time_streaming is True
        assert config.method_breakdown is True
        assert config.latency_histogram is True
    
    def test_custom_config(self):
        """Test custom configuration."""
        config = TelemetryConfig(
            enabled=False,
            max_events=500,
            export_format="csv",
            export_path="/tmp/telemetry.csv"
        )
        
        assert config.enabled is False
        assert config.max_events == 500
        assert config.export_format == "csv"
        assert config.export_path == "/tmp/telemetry.csv"
    
    def test_serialization(self):
        """Test serialization."""
        config = TelemetryConfig()
        
        # Test to_dict
        data = config.to_dict()
        assert isinstance(data, dict)
        assert "enabled" in data
        assert "max_events" in data
        
        # Test from_dict
        loaded_config = TelemetryConfig.from_dict(data)
        assert loaded_config.enabled == config.enabled
        assert loaded_config.max_events == config.max_events


class TestMonitorConfig:
    """Test MonitorConfig class."""
    
    def test_default_config(self):
        """Test default configuration."""
        config = MonitorConfig()
        
        assert config.enabled is True
        assert config.check_interval == 30
        assert config.warning_threshold == 0.8
        assert config.critical_threshold == 0.95
        assert config.prediction_window == 300
        assert config.alert_callbacks is None
        assert config.history_size == 100
    
    def test_custom_config(self):
        """Test custom configuration."""
        def dummy_callback(status):
            pass
        
        config = MonitorConfig(
            enabled=False,
            check_interval=60,
            warning_threshold=0.7,
            critical_threshold=0.9,
            alert_callbacks=[dummy_callback]
        )
        
        assert config.enabled is False
        assert config.check_interval == 60
        assert config.warning_threshold == 0.7
        assert config.critical_threshold == 0.9
        assert config.alert_callbacks == [dummy_callback]
    
    def test_serialization(self):
        """Test serialization."""
        config = MonitorConfig()
        
        # Test to_dict
        data = config.to_dict()
        assert isinstance(data, dict)
        assert "enabled" in data
        assert "check_interval" in data
        
        # Test from_dict
        loaded_config = MonitorConfig.from_dict(data)
        assert loaded_config.enabled == config.enabled
        assert loaded_config.check_interval == config.check_interval


class TestAPIConfig:
    """Test APIConfig class."""
    
    def test_default_config(self):
        """Test default configuration."""
        config = APIConfig()
        
        assert config.auto_discover is True
        assert config.lsp_host == "127.0.0.1"
        assert config.grpc_host == "127.0.0.1"
        assert config.lsp_port is None
        assert config.grpc_port is None
        assert config.oauth_token is None
        assert config.csrf_token is None
        assert config.timeout == 30.0
        assert config.max_retries == 3
        assert config.retry_delay == 1.0
    
    def test_custom_config(self):
        """Test custom configuration."""
        config = APIConfig(
            auto_discover=False,
            lsp_host="192.168.1.100",
            lsp_port=43353,
            grpc_port=40159,
            oauth_token="test_token",
            timeout=60.0
        )
        
        assert config.auto_discover is False
        assert config.lsp_host == "192.168.1.100"
        assert config.lsp_port == 43353
        assert config.grpc_port == 40159
        assert config.oauth_token == "test_token"
        assert config.timeout == 60.0
    
    def test_serialization(self):
        """Test serialization."""
        config = APIConfig()
        
        # Test to_dict
        data = config.to_dict()
        assert isinstance(data, dict)
        assert "auto_discover" in data
        assert "lsp_host" in data
        
        # Test from_dict
        loaded_config = APIConfig.from_dict(data)
        assert loaded_config.auto_discover == config.auto_discover
        assert loaded_config.lsp_host == config.lsp_host
    
    def test_file_operations(self):
        """Test file save/load operations."""
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.json') as f:
            config_file = f.name
        
        try:
            # Create config
            config = APIConfig(
                auto_discover=False,
                lsp_host="test.example.com",
                timeout=45.0
            )
            
            # Save to file
            config.save(config_file)
            
            # Load from file
            loaded_config = APIConfig.load(config_file)
            
            assert loaded_config.auto_discover == config.auto_discover
            assert loaded_config.lsp_host == config.lsp_host
            assert loaded_config.timeout == config.timeout
            
        finally:
            if os.path.exists(config_file):
                os.unlink(config_file)

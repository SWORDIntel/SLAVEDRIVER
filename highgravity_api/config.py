"""Configuration management for HIGHGRAVITY API."""

import json
from dataclasses import dataclass, field
from typing import Optional, Dict, Any
from pathlib import Path


@dataclass
class EvasionConfig:
    """Configuration for evasion tactics."""
    # Jitter configuration
    jitter_enabled: bool = True
    jitter_type: str = 'adaptive'  # 'gaussian', 'poisson', 'adaptive', 'circadian'
    jitter_base_ms: int = 100
    jitter_window_size: int = 10
    
    # Load balancing
    load_balance_enabled: bool = True
    load_balance_strategy: str = 'weighted_round_robin'
    connection_pool_min: int = 5
    connection_pool_max: int = 20
    health_check_interval: int = 30
    
    # Traffic shaping
    traffic_shaping_enabled: bool = True
    burst_size: int = 10
    burst_interval: float = 1.0
    base_rate_per_second: int = 100
    
    # Camouflage
    camouflage_enabled: bool = True
    legitimate_ratio: float = 0.3
    payload_randomization: bool = True
    
    # Session rotation
    session_rotation_enabled: bool = True
    rotation_interval_seconds: int = 300
    workspace_count: int = 5
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'jitter_enabled': self.jitter_enabled,
            'jitter_type': self.jitter_type,
            'jitter_base_ms': self.jitter_base_ms,
            'jitter_window_size': self.jitter_window_size,
            'load_balance_enabled': self.load_balance_enabled,
            'load_balance_strategy': self.load_balance_strategy,
            'connection_pool_min': self.connection_pool_min,
            'connection_pool_max': self.connection_pool_max,
            'health_check_interval': self.health_check_interval,
            'traffic_shaping_enabled': self.traffic_shaping_enabled,
            'burst_size': self.burst_size,
            'burst_interval': self.burst_interval,
            'base_rate_per_second': self.base_rate_per_second,
            'camouflage_enabled': self.camouflage_enabled,
            'legitimate_ratio': self.legitimate_ratio,
            'payload_randomization': self.payload_randomization,
            'session_rotation_enabled': self.session_rotation_enabled,
            'rotation_interval_seconds': self.rotation_interval_seconds,
            'workspace_count': self.workspace_count,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'EvasionConfig':
        return cls(**data)


@dataclass
class TelemetryConfig:
    """Configuration for telemetry capture."""
    enabled: bool = True
    capture_payloads: bool = True
    capture_headers: bool = False  # Don't capture sensitive headers
    max_events_in_memory: int = 10000
    flush_interval_seconds: int = 60
    capture_file: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'enabled': self.enabled,
            'capture_payloads': self.capture_payloads,
            'capture_headers': self.capture_headers,
            'max_events_in_memory': self.max_events_in_memory,
            'flush_interval_seconds': self.flush_interval_seconds,
            'capture_file': self.capture_file,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'TelemetryConfig':
        return cls(**data)


@dataclass
class MonitorConfig:
    """Configuration for limit monitoring."""
    enabled: bool = True
    check_interval_seconds: int = 5
    warning_threshold_percent: float = 80.0
    predict_exhaustion: bool = True
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'enabled': self.enabled,
            'check_interval_seconds': self.check_interval_seconds,
            'warning_threshold_percent': self.warning_threshold_percent,
            'predict_exhaustion': self.predict_exhaustion,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'MonitorConfig':
        return cls(**data)


@dataclass
class APIConfig:
    """Main API configuration."""
    # Connection settings
    auto_discover: bool = True
    lsp_host: str = '127.0.0.1'
    lsp_port: Optional[int] = None
    grpc_port: Optional[int] = None
    csrf_token: Optional[str] = None
    api_key: Optional[str] = None
    
    # Timeouts
    connect_timeout: float = 5.0
    request_timeout: float = 30.0
    
    # Feature toggles
    evasion: EvasionConfig = field(default_factory=EvasionConfig)
    telemetry: TelemetryConfig = field(default_factory=TelemetryConfig)
    monitoring: MonitorConfig = field(default_factory=MonitorConfig)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'auto_discover': self.auto_discover,
            'lsp_host': self.lsp_host,
            'lsp_port': self.lsp_port,
            'grpc_port': self.grpc_port,
            'csrf_token': self.csrf_token,
            'api_key': self.api_key,
            'connect_timeout': self.connect_timeout,
            'request_timeout': self.request_timeout,
            'evasion': self.evasion.to_dict(),
            'telemetry': self.telemetry.to_dict(),
            'monitoring': self.monitoring.to_dict(),
        }
    
    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)
    
    def save(self, path: Path) -> None:
        path.write_text(self.to_json())
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'APIConfig':
        evasion_data = data.pop('evasion', {})
        telemetry_data = data.pop('telemetry', {})
        monitoring_data = data.pop('monitoring', {})
        
        return cls(
            evasion=EvasionConfig.from_dict(evasion_data),
            telemetry=TelemetryConfig.from_dict(telemetry_data),
            monitoring=MonitorConfig.from_dict(monitoring_data),
            **data
        )
    
    @classmethod
    def from_json(cls, json_str: str) -> 'APIConfig':
        return cls.from_dict(json.loads(json_str))
    
    @classmethod
    def from_file(cls, path: Path) -> 'APIConfig':
        return cls.from_json(path.read_text())

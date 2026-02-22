"""
HIGHGRAVITY External API - Production-grade Python API for Antigravity capabilities.

This package provides a unified interface for:
- LSP/gRPC communication with Antigravity
- Advanced evasion tactics (jitter, load balancing, traffic shaping)
- Real-time limit monitoring
- Comprehensive telemetry capture
- Command routing proof

Usage:
    from highgravity_api import HighGravityAPI

    # Auto-discover and connect
    api = HighGravityAPI(auto_discover=True)

    # Send requests with automatic evasion
    response = api.lsp_call('textDocument/completion', {...})

    # Get routing proof
    proof = api.router.get_routing_proof(...)

    # Monitor limits
    status = api.limit_monitor.check()

    # Get telemetry
    stats = api.telemetry.get_stats()
"""

__version__ = "1.0.0"
__author__ = "HIGHGRAVITY Team"

# Core API classes
from .api import HighGravityAPI
from .standalone_api import StandaloneHighGravityAPI

# Configuration
from .config import APIConfig, EvasionConfig, TelemetryConfig, MonitorConfig
from .standalone_config import StandaloneConfig, OAuthConfig

# Subsystems
from .connection import ConnectionPool, LSPConnection
from .routing import RoutingManager, RoutingProof
from .evasion import EvasionEngine, RequestContext
from .telemetry import TelemetrySystem, TelemetryEvent, EventType
from .monitor import LimitMonitor, LimitStatus

# Standalone components
from .oauth_token_manager import OAuthTokenManager, TokenInfo
from .direct_backend import DirectBackendClient, GrpcResponse
from .local_lsp import LocalLSPServer

# Dashboard and control
from .dashboard import (
    DashboardServer,
    DashboardHandler,
    get_dashboard,
    setup_dashboard
)

# Public API
__all__ = [
    # Main classes
    "HighGravityAPI",
    "StandaloneHighGravityAPI",
    
    # Configuration
    "APIConfig",
    "StandaloneConfig", 
    "OAuthConfig",
    "EvasionConfig",
    "TelemetryConfig",
    "MonitorConfig",
    
    # Core components
    "ConnectionPool",
    "LSPConnection",
    "RoutingManager",
    "RoutingProof",
    "EvasionEngine",
    "RequestContext",
    "TelemetrySystem",
    "TelemetryEvent",
    "EventType",
    "LimitMonitor",
    "LimitStatus",
    
    # Standalone components
    "OAuthTokenManager",
    "TokenInfo",
    "DirectBackendClient",
    "GrpcResponse",
    "LocalLSPServer",
    
    # Windsurf integration
    "WindsurfProxyHandler",
    "WindsurfProxyServer",
    "WindsurfIntegration",
    "get_windsurf_integration",
    "setup_windsurf_proxy",
    
    # Dashboard and control
    "DashboardServer",
    "DashboardHandler",
    "get_dashboard",
    "setup_dashboard",
    
    # Custom URL handler
    "CustomURLHandler",
    "PerWindowOAuthManager",
    "get_global_url_handler",
    "register_global_handler",
    "launch_global_oauth",
]

"""Example of Windsurf integration with HIGHGRAVITY API."""

import sys
import os
import time
import json
from pathlib import Path

# Add parent directory to path
parent_dir = Path(__file__).parent.parent
sys.path.insert(0, str(parent_dir))

from highgravity_api.enhanced_standalone_api import EnhancedStandaloneHighGravityAPI
from highgravity_api.standalone_config import StandaloneConfig
from highgravity_api.windsurf_proxy import (
    WindsurfIntegration,
    WindsurfProxyServer,
    setup_windsurf_proxy
)


def example_windsurf_proxy():
    """Example of Windsurf proxy setup and usage."""
    
    print("=== Windsurf Proxy Integration Example ===\n")
    
    # Create HIGHGRAVITY API instance
    print("1. Creating HIGHGRAVITY API instance...")
    config = StandaloneConfig(
        backend_host="daily-cloudcode-pa.googleapis.com",
        enable_per_window_auth=True,
        enable_telemetry=True,
        enable_evasion=True,
        enable_limit_monitoring=True
    )
    
    api = EnhancedStandaloneHighGravityAPI(
        config=config,
        window_id="windsurf_integration",
        enable_per_window_auth=True
    )
    
    print("✓ HIGHGRAVITY API created")
    print()
    
    # Setup Windsurf proxy
    print("2. Setting up Windsurf proxy server...")
    proxy = setup_windsurf_proxy(api, port=9999)
    
    print(f"✓ Proxy server running on {proxy.host}:{proxy.port}")
    print()
    
    # Show configuration
    print("3. Windsurf Configuration:")
    print(f"   Proxy URL: http://{proxy.host}:{proxy.port}")
    print(f"   Backend: highgravity_antigravity")
    print(f"   Mode: secondary")
    print()
    
    print("4. Features Enabled:")
    print(f"   ✓ Evasion: {config.enable_evasion}")
    print(f"   ✓ Telemetry: {config.enable_telemetry}")
    print(f"   ✓ Rate Limit Bypass: {config.enable_limit_monitoring}")
    print(f"   ✓ Per-Window Auth: {config.enable_per_window_auth}")
    print()
    
    # Show proxy stats
    print("5. Proxy Statistics:")
    stats = proxy.get_stats()
    print(f"   Running: {stats['running']}")
    print(f"   Handler Stats: {stats['handler_stats']}")
    print()
    
    # Simulate API calls
    print("6. Simulating Windsurf API calls:")
    
    test_requests = [
        {
            'endpoint': '/v1beta/models/gemini-pro:generateContent',
            'data': {
                'model': 'gemini-pro',
                'contents': [{'role': 'user', 'parts': [{'text': 'Hello'}]}]
            }
        },
        {
            'endpoint': '/v1beta/models/gemini-pro:countTokens',
            'data': {
                'model': 'gemini-pro',
                'contents': [{'role': 'user', 'parts': [{'text': 'Test'}]}]
            }
        }
    ]
    
    for i, request in enumerate(test_requests, 1):
        print(f"   Request {i}: {request['endpoint']}")
        print(f"   Data: {json.dumps(request['data'])[:80]}...")
        print()
    
    print("✓ Proxy is ready to handle Windsurf API calls")
    print()
    
    # Show how to configure Windsurf
    print("7. To configure Windsurf:")
    print("   Set API endpoint to: http://localhost:9999")
    print("   All calls will be proxied through HIGHGRAVITY API")
    print("   with evasion, telemetry, and rate limit bypass")
    print()
    
    return proxy, api


def example_secondary_mode():
    """Example of secondary mode integration."""
    
    print("=== Secondary Mode Integration ===\n")
    
    print("Secondary mode allows Windsurf to use HIGHGRAVITY API")
    print("as a fallback/secondary backend while maintaining")
    print("primary connection to its original backend.")
    print()
    
    # Create integration
    print("1. Creating Windsurf integration...")
    
    config = StandaloneConfig(enable_per_window_auth=True)
    api = EnhancedStandaloneHighGravityAPI(config=config)
    
    integration = WindsurfIntegration(api, enable_proxy=True)
    
    if integration.initialize():
        print("✓ Integration initialized")
    else:
        print("✗ Integration failed")
        return None
    
    print()
    
    # Show secondary mode config
    print("2. Secondary Mode Configuration:")
    settings = integration.configure_windsurf_settings()
    print(json.dumps(settings, indent=2))
    print()
    
    # Show status
    print("3. Integration Status:")
    status = integration.get_status()
    print(json.dumps(status, indent=2))
    print()
    
    return integration


def example_request_routing():
    """Example of request routing with evasion."""
    
    print("=== Request Routing with Evasion ===\n")
    
    print("This shows how Windsurf calls are routed through")
    print("HIGHGRAVITY API with evasion techniques applied.")
    print()
    
    # Create API with evasion
    config = StandaloneConfig(
        enable_evasion=True,
        enable_telemetry=True
    )
    
    api = EnhancedStandaloneHighGravityAPI(config=config)
    proxy = setup_windsurf_proxy(api, port=9998)
    
    print("1. Routing Flow:")
    print("   Windsurf → Proxy → HIGHGRAVITY API → Antigravity Backend")
    print()
    
    print("2. Evasion Applied:")
    print("   ✓ Request mutation")
    print("   ✓ Routing proof generation")
    print("   ✓ Token rotation")
    print("   ✓ Rate limit bypass")
    print()
    
    print("3. Telemetry Captured:")
    print("   ✓ Request/response logging")
    print("   ✓ Performance metrics")
    print("   ✓ Error tracking")
    print()
    
    print("4. Proxy Endpoint:")
    print(f"   http://{proxy.host}:{proxy.port}")
    print()
    
    return proxy


def example_dual_backend():
    """Example of dual backend configuration."""
    
    print("=== Dual Backend Configuration ===\n")
    
    print("Windsurf can be configured to use both:")
    print("  Primary: Original Windsurf backend")
    print("  Secondary: HIGHGRAVITY API (Antigravity)")
    print()
    
    # Setup primary and secondary
    print("1. Primary Backend (Windsurf Default):")
    print("   Endpoint: https://generativelanguage.googleapis.com")
    print("   Auth: Windsurf API key")
    print()
    
    print("2. Secondary Backend (HIGHGRAVITY):")
    
    config = StandaloneConfig()
    api = EnhancedStandaloneHighGravityAPI(config=config)
    proxy = setup_windsurf_proxy(api, port=9997)
    
    print(f"   Proxy: http://{proxy.host}:{proxy.port}")
    print("   Backend: daily-cloudcode-pa.googleapis.com")
    print("   Auth: OAuth with per-window tokens")
    print("   Features: Evasion, Telemetry, Rate Limit Bypass")
    print()
    
    print("3. Failover Behavior:")
    print("   - Primary fails → Auto-switch to Secondary")
    print("   - Secondary active → Apply evasion techniques")
    print("   - Both available → Load balance between them")
    print()
    
    print("4. Configuration Example:")
    dual_config = {
        'primary': {
            'endpoint': 'https://generativelanguage.googleapis.com',
            'api_key': '${WINDSURF_API_KEY}',
            'priority': 1
        },
        'secondary': {
            'endpoint': f'http://{proxy.host}:{proxy.port}',
            'mode': 'highgravity_proxy',
            'priority': 2,
            'features': ['evasion', 'telemetry', 'rate_limit_bypass']
        }
    }
    print(json.dumps(dual_config, indent=2))
    print()
    
    return proxy


def example_health_monitoring():
    """Example of health monitoring for Windsurf proxy."""
    
    print("=== Health Monitoring ===\n")
    
    # Setup proxy
    config = StandaloneConfig()
    api = EnhancedStandaloneHighGravityAPI(config=config)
    proxy = setup_windsurf_proxy(api, port=9996)
    
    print("1. Health Check Endpoint:")
    print(f"   GET http://{proxy.host}:{proxy.port}/health")
    print()
    
    # Simulate health check
    print("2. Health Status:")
    health = {
        'status': 'healthy',
        'proxy_stats': proxy.handler.get_stats()
    }
    print(json.dumps(health, indent=2))
    print()
    
    print("3. Monitoring Metrics:")
    print("   ✓ Request count")
    print("   ✓ Error count")
    print("   ✓ Success rate")
    print("   ✓ Handler availability")
    print()
    
    print("4. Alert Conditions:")
    print("   - Error rate > 10% → Alert")
    print("   - Proxy down → Failover to primary")
    print("   - Backend slow → Apply evasion")
    print()
    
    return proxy


if __name__ == "__main__":
    print("HIGHGRAVITY API - Windsurf Integration Examples")
    print("=" * 60)
    print()
    
    # Run examples
    try:
        example_windsurf_proxy()
        print("=" * 60)
        print()
        
        example_secondary_mode()
        print("=" * 60)
        print()
        
        example_request_routing()
        print("=" * 60)
        print()
        
        example_dual_backend()
        print("=" * 60)
        print()
        
        example_health_monitoring()
        
        print("\n" + "=" * 60)
        print("Windsurf Integration Examples Complete!")
        print()
        print("Key Features:")
        print("✓ Proxy server for Windsurf API calls")
        print("✓ Secondary mode with fallback support")
        print("✓ Request routing with evasion")
        print("✓ Dual backend configuration")
        print("✓ Health monitoring and metrics")
        print()
        print("Usage:")
        print("1. Start proxy: python3 -m highgravity_api.windsurf_proxy")
        print("2. Configure Windsurf: Set endpoint to http://localhost:9999")
        print("3. All calls automatically routed through HIGHGRAVITY API")
        print("4. Evasion, telemetry, and rate limit bypass applied")
        
    except KeyboardInterrupt:
        print("\n\nExamples interrupted by user")

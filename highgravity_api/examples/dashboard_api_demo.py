"""Example of using the HIGHGRAVITY API Dashboard and REST API."""

import sys
import os
import time
import json
from pathlib import Path

# Add parent directory to path
parent_dir = Path(__file__).parent.parent
sys.path.insert(0, str(parent_dir))

from highgravity_api import (
    EnhancedStandaloneHighGravityAPI,
    setup_windsurf_proxy,
    setup_dashboard
)
from highgravity_api.standalone_config import StandaloneConfig


def example_full_setup():
    """Example of full setup with dashboard and proxy."""
    
    print("=== HIGHGRAVITY API Dashboard & Proxy Setup ===\n")
    
    # Create API instance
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
        window_id="dashboard_demo",
        enable_per_window_auth=True
    )
    
    print("✓ API instance created")
    print()
    
    # Setup Windsurf proxy
    print("2. Setting up Windsurf proxy...")
    proxy = setup_windsurf_proxy(api, port=9999)
    print(f"✓ Proxy running on http://{proxy.host}:{proxy.port}")
    print()
    
    # Setup Dashboard
    print("3. Setting up Dashboard...")
    dashboard = setup_dashboard(api, windsurf_proxy=proxy, port=8080)
    print(f"✓ Dashboard running on {dashboard.get_url()}")
    print()
    
    # Show all endpoints
    print("4. Available Endpoints:")
    print()
    print("   Dashboard UI:")
    print(f"   {dashboard.get_url()}")
    print()
    print("   Windsurf Proxy:")
    print(f"   http://{proxy.host}:{proxy.port}")
    print()
    print("   API Endpoints:")
    print("   GET  /api/status           - System status")
    print("   GET  /api/features         - Feature toggles")
    print("   POST /api/features         - Update features")
    print("   GET  /api/config           - Configuration")
    print("   POST /api/config           - Update config")
    print("   GET  /api/oauth            - OAuth status")
    print("   POST /api/oauth/refresh    - Refresh tokens")
    print("   GET  /api/stats            - Statistics")
    print("   GET  /api/logs             - Recent logs")
    print("   POST /api/proxy/start      - Start proxy")
    print("   POST /api/proxy/stop       - Stop proxy")
    print("   GET  /api/windows          - List windows")
    print("   POST /api/security/reset   - Reset config")
    print()
    
    return api, proxy, dashboard


def example_api_usage():
    """Example of using REST API endpoints."""
    
    print("=== REST API Usage Examples ===\n")
    
    print("1. Check System Status:")
    print("   curl http://localhost:8080/api/status")
    print()
    print("   Expected Response:")
    print('''   {
     "status": "ok",
     "api_connected": true,
     "proxy_running": true,
     "features": {
       "per_window_auth": true,
       "telemetry": true,
       "evasion": true,
       "limit_monitoring": true
     }
   }''')
    print()
    
    print("2. Get Feature Toggles:")
    print("   curl http://localhost:8080/api/features")
    print()
    
    print("3. Enable/Disable Features:")
    print("   curl -X POST http://localhost:8080/api/features \\")
    print("     -H 'Content-Type: application/json' \\")
    print('     -d \'{"evasion": true, "telemetry": true}\'')
    print()
    
    print("4. Get OAuth Status:")
    print("   curl http://localhost:8080/api/oauth")
    print()
    
    print("5. Refresh OAuth Tokens:")
    print("   curl -X POST http://localhost:8080/api/oauth/refresh")
    print()
    
    print("6. Get Statistics:")
    print("   curl http://localhost:8080/api/stats")
    print()
    
    print("7. View Recent Logs:")
    print("   curl 'http://localhost:8080/api/logs?limit=50&level=error'")
    print()
    
    print("8. Control Proxy:")
    print("   # Start proxy")
    print("   curl -X POST http://localhost:8080/api/proxy/start")
    print()
    print("   # Stop proxy")
    print("   curl -X POST http://localhost:8080/api/proxy/stop")
    print()
    
    print("9. Manage Windows:")
    print("   # List windows")
    print("   curl http://localhost:8080/api/windows")
    print()
    print("   # Launch auth for window")
    print("   curl -X POST http://localhost:8080/api/windows/vscode_main/auth")
    print()
    
    print("10. Security Operations:")
    print("    # Change password")
    print("    curl -X POST http://localhost:8080/api/security/change-password \\")
    print("      -H 'Content-Type: application/json' \\")
    print('      -d \'{"old_password": "old", "new_password": "new"}\'')
    print()
    print("    # Reset configuration")
    print("    curl -X POST http://localhost:8080/api/security/reset")
    print()


def example_dashboard_features():
    """Example of dashboard features."""
    
    print("=== Dashboard Features ===\n")
    
    print("The web dashboard provides:")
    print()
    
    print("1. System Status Panel:")
    print("   ✓ API connection status")
    print("   ✓ Proxy running status")
    print("   ✓ Uptime display")
    print("   ✓ Real-time refresh")
    print()
    
    print("2. Feature Toggle Controls:")
    print("   ✓ Per-Window Auth - ON/OFF switch")
    print("   ✓ Telemetry - ON/OFF switch")
    print("   ✓ Evasion - ON/OFF switch")
    print("   ✓ Limit Monitoring - ON/OFF switch")
    print()
    
    print("3. Proxy Control Panel:")
    print("   ✓ Start/Stop buttons")
    print("   ✓ Proxy URL display")
    print("   ✓ Request count")
    print("   ✓ Error count")
    print("   ✓ Success rate")
    print()
    
    print("4. OAuth Management:")
    print("   ✓ Client ID display")
    print("   ✓ Token status")
    print("   ✓ Refresh tokens button")
    print("   ✓ View valid scopes")
    print()
    
    print("5. Live Logs:")
    print("   ✓ Real-time log streaming")
    print("   ✓ Filter by level (info, warning, error)")
    print("   ✓ Timestamp display")
    print("   ✓ Auto-refresh every 5 seconds")
    print()
    
    print("6. Security Panel:")
    print("   ✓ Change encryption password")
    print("   ✓ Export configuration")
    print("   ✓ Reset configuration (with confirmation)")
    print()


def example_programmatic_control():
    """Example of programmatic API control."""
    
    print("=== Programmatic Control ===\n")
    
    print("Example Python code to control the API:")
    print()
    
    print("```python")
    print("import requests")
    print()
    print("DASHBOARD_URL = 'http://localhost:8080'")
    print()
    print("# Check status")
    print("response = requests.get(f'{DASHBOARD_URL}/api/status')")
    print("status = response.json()")
    print("print(f'API Connected: {status[\"api_connected\"]}')")
    print()
    print("# Enable evasion")
    print("requests.post(f'{DASHBOARD_URL}/api/features',")
    print("              json={'evasion': True})")
    print()
    print("# Refresh OAuth tokens")
    print("response = requests.post(f'{DASHBOARD_URL}/api/oauth/refresh')")
    print("result = response.json()")
    print("print(f'Tokens refreshed: {result[\"success\"]}')")
    print()
    print("# Get logs")
    print("response = requests.get(f'{DASHBOARD_URL}/api/logs?limit=10')")
    print("logs = response.json()")
    print("for log in logs['logs']:")
    print("    print(f'[{log[\"level\"]}] {log[\"message\"]}')")
    print()
    print("# Start proxy")
    print("requests.post(f'{DASHBOARD_URL}/api/proxy/start')")
    print()
    print("# Stop proxy")
    print("requests.post(f'{DASHBOARD_URL}/api/proxy/stop')")
    print("```")
    print()


def example_monitoring_integration():
    """Example of monitoring integration."""
    
    print("=== Monitoring Integration ===\n")
    
    print("Health Check Endpoint:")
    print("  GET http://localhost:8080/api/health")
    print()
    print("Returns:")
    print('''  {
    "status": "healthy",
    "timestamp": 1771723456.789,
    "checks": {
      "api": "connected",
      "proxy": "running",
      "config": "ok"
    }
  }''')
    print()
    
    print("Integration with monitoring tools:")
    print()
    print("Prometheus:")
    print("  - Use /api/stats for metrics")
    print("  - Poll every 15 seconds")
    print("  - Track request_count, error_count")
    print()
    
    print("Datadog:")
    print("  - Use /api/logs for error tracking")
    print("  - Filter by level=error")
    print("  - Set up alerts for high error rates")
    print()
    
    print("Custom Monitoring:")
    print("```python")
    print("import time")
    print("import requests")
    print()
    print("def monitor():")
    print("    while True:")
    print("        # Check health")
    print("        health = requests.get('http://localhost:8080/api/health').json()")
    print("        if health['checks']['api'] != 'connected':")
    print("            alert('API disconnected!')")
    print()
    print("        # Check stats")
    print("        stats = requests.get('http://localhost:8080/api/stats').json()")
    print("        if stats['proxy']['handler_stats']['error_count'] > 10:")
    print("            alert('High error rate!')")
    print()
    print("        time.sleep(30)")
    print("```")
    print()


def example_automation_scripts():
    """Example automation scripts using the API."""
    
    print("=== Automation Scripts ===\n")
    
    print("1. Daily Health Check Script:")
    print("```bash")
    print("#!/bin/bash")
    print("# health_check.sh")
    print()
    print("API_URL='http://localhost:8080'")
    print()
    print("# Check health")
    print('''STATUS=$(curl -s $API_URL/api/health | jq -r '.checks.api')''')
    print()
    print("if [ \"$STATUS\" != 'connected' ]; then")
    print("    echo 'ALERT: API is not connected'")
    print("    # Send alert email/notification")
    print("fi")
    print()
    print("# Get stats")
    print('''REQUESTS=$(curl -s $API_URL/api/stats | jq -r '.proxy.handler_stats.request_count')''')
    print('''ERRORS=$(curl -s $API_URL/api/stats | jq -r '.proxy.handler_stats.error_count')''')
    print()
    print("echo \"Requests: $REQUESTS, Errors: $ERRORS\"")
    print("```")
    print()
    
    print("2. Backup Configuration Script:")
    print("```bash")
    print("#!/bin/bash")
    print("# backup_config.sh")
    print()
    print("API_URL='http://localhost:8080'")
    print("BACKUP_DIR='/backup/highgravity'")
    print()
    print("mkdir -p $BACKUP_DIR")
    print()
    print("# Export config")
    print("curl -s $API_URL/api/config > $BACKUP_DIR/config_$(date +%Y%m%d).json")
    print()
    print("# Export logs")
    print("curl -s '$API_URL/api/logs?limit=1000' > $BACKUP_DIR/logs_$(date +%Y%m%d).json")
    print()
    print("echo 'Backup completed'")
    print("```")
    print()
    
    print("3. Toggle Features Based on Time:")
    print("```python")
    print("#!/usr/bin/env python3")
    print("# auto_features.py")
    print()
    print("import requests")
    print("from datetime import datetime")
    print()
    print("API_URL = 'http://localhost:8080'")
    print()
    print("# Disable evasion during business hours")
    print("hour = datetime.now().hour")
    print("if 9 <= hour <= 17:  # 9 AM to 5 PM")
    print("    requests.post(f'{API_URL}/api/features',")
    print("                  json={'evasion': False})")
    print("    print('Evasion disabled for business hours')")
    print("else:")
    print("    requests.post(f'{API_URL}/api/features',")
    print("                  json={'evasion': True})")
    print("    print('Evasion enabled for off-hours')")
    print("```")
    print()


if __name__ == "__main__":
    print("HIGHGRAVITY API - Dashboard & REST API Examples")
    print("=" * 60)
    print()
    
    # Run examples
    example_full_setup()
    print("=" * 60)
    print()
    
    example_api_usage()
    print("=" * 60)
    print()
    
    example_dashboard_features()
    print("=" * 60)
    print()
    
    example_programmatic_control()
    print("=" * 60)
    print()
    
    example_monitoring_integration()
    print("=" * 60)
    print()
    
    example_automation_scripts()
    
    print("\n" + "=" * 60)
    print("Dashboard & API Examples Complete!")
    print()
    print("Quick Start:")
    print("1. python3 -m highgravity_api.dashboard")
    print("2. Open http://localhost:8080/dashboard")
    print("3. Use curl or browser to control features")
    print()
    print("Key Features:")
    print("✓ Web dashboard with real-time controls")
    print("✓ REST API for all features")
    print("✓ System status monitoring")
    print("✓ Feature toggle controls")
    print("✓ OAuth management")
    print("✓ Live log streaming")
    print("✓ Security operations")
    print("✓ Automation support")

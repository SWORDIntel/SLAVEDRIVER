"""HIGHGRAVITY API Dashboard - Web interface and REST API for feature control."""

import json
import time
import threading
from typing import Dict, Any, Optional, List
from pathlib import Path
import http.server
import socketserver
from urllib.parse import parse_qs, urlparse

from .secure_config import SecureConfigManager, get_config_manager
from .custom_url_handler import PerWindowOAuthManager
from .windsurf_proxy import WindsurfProxyServer


class DashboardHandler:
    """Handler for dashboard API requests."""
    
    def __init__(self, highgravity_api, windsurf_proxy=None):
        self.api = highgravity_api
        self.windsurf_proxy = windsurf_proxy
        self.config_manager = get_config_manager()
        self._logs: List[Dict[str, Any]] = []
        self._max_logs = 1000
    
    def log_event(self, level: str, message: str, data: Dict = None):
        """Log an event."""
        log_entry = {
            'timestamp': time.time(),
            'level': level,
            'message': message,
            'data': data or {}
        }
        self._logs.append(log_entry)
        
        # Keep only last N logs
        if len(self._logs) > self._max_logs:
            self._logs = self._logs[-self._max_logs:]
    
    def handle_request(self, method: str, path: str, 
                      query_params: Dict, body: Dict = None) -> Dict[str, Any]:
        """Handle API request."""
        try:
            # API routes
            if path.startswith('/api/'):
                return self._handle_api_request(method, path, query_params, body)
            
            # Dashboard HTML
            elif path == '/dashboard' or path == '/':
                return self._serve_dashboard()
            
            # Static assets
            elif path.startswith('/static/'):
                return self._serve_static(path)
            
            else:
                return {'error': 'Not found', 'status': 404}
                
        except Exception as e:
            self.log_event('error', f'Request failed: {str(e)}', {'path': path})
            return {'error': str(e), 'status': 500}
    
    def _handle_api_request(self, method: str, path: str, 
                           query_params: Dict, body: Dict = None) -> Dict[str, Any]:
        """Handle API endpoint requests."""
        endpoint = path.replace('/api/', '')
        
        # Status endpoints
        if endpoint == 'status':
            return self._get_status()
        
        # Feature control
        elif endpoint == 'features':
            if method == 'GET':
                return self._get_features()
            elif method == 'POST':
                return self._update_features(body or {})
        
        # Configuration
        elif endpoint == 'config':
            if method == 'GET':
                return self._get_config()
            elif method == 'POST':
                return self._update_config(body or {})
        
        # OAuth management
        elif endpoint == 'oauth':
            return self._get_oauth_status()
        
        elif endpoint == 'oauth/refresh':
            return self._refresh_oauth()
        
        elif endpoint == 'oauth/scopes':
            return self._get_oauth_scopes()
        
        # Statistics
        elif endpoint == 'stats':
            return self._get_stats()
        
        # Logs
        elif endpoint == 'logs':
            return self._get_logs(query_params)
        
        # Proxy control
        elif endpoint == 'proxy/start':
            return self._start_proxy()
        
        elif endpoint == 'proxy/stop':
            return self._stop_proxy()
        
        elif endpoint == 'proxy/status':
            return self._get_proxy_status()
        
        # Window management
        elif endpoint == 'windows':
            return self._get_windows()
        
        elif endpoint.startswith('windows/'):
            parts = endpoint.split('/')
            if len(parts) >= 3:
                window_id = parts[1]
                action = parts[2]
                
                if action == 'auth':
                    return self._launch_window_auth(window_id)
                elif action == 'token':
                    return self._get_window_token(window_id)
                elif action == 'unregister':
                    return self._unregister_window(window_id)
        
        # Security
        elif endpoint == 'security/change-password':
            return self._change_password(body or {})
        
        elif endpoint == 'security/reset':
            return self._reset_config()
        
        # Health
        elif endpoint == 'health':
            return self._get_health()
        
        else:
            return {'error': f'Unknown endpoint: {endpoint}', 'status': 404}
    
    def _get_status(self) -> Dict[str, Any]:
        """Get system status."""
        return {
            'status': 'ok',
            'api_connected': self.api._connected if hasattr(self.api, '_connected') else False,
            'proxy_running': self.windsurf_proxy.is_running() if self.windsurf_proxy else False,
            'features': self._get_features(),
            'timestamp': time.time()
        }
    
    def _get_features(self) -> Dict[str, Any]:
        """Get feature toggles."""
        config = self.config_manager.config
        return {
            'per_window_auth': config.enable_per_window_auth,
            'telemetry': config.enable_telemetry,
            'evasion': config.enable_evasion,
            'limit_monitoring': config.enable_limit_monitoring,
            'encryption': config.use_encryption,
            'tpm': config.use_tpm
        }
    
    def _update_features(self, body: Dict) -> Dict[str, Any]:
        """Update feature toggles."""
        config = self.config_manager.config
        
        # Update features
        if 'per_window_auth' in body:
            config.enable_per_window_auth = bool(body['per_window_auth'])
        if 'telemetry' in body:
            config.enable_telemetry = bool(body['telemetry'])
        if 'evasion' in body:
            config.enable_evasion = bool(body['evasion'])
        if 'limit_monitoring' in body:
            config.enable_limit_monitoring = bool(body['limit_monitoring'])
        
        # Save config
        self.config_manager.save_config()
        
        self.log_event('info', 'Features updated', body)
        
        return {
            'success': True,
            'features': self._get_features()
        }
    
    def _get_config(self) -> Dict[str, Any]:
        """Get current configuration."""
        config = self.config_manager.config
        return {
            'backend': {
                'host': config.backend_host,
                'port': config.backend_port,
                'tls': config.use_tls
            },
            'oauth': {
                'client_id': config.oauth.client_id,
                'scopes': config.oauth.scopes,
                'redirect_uri': config.oauth.redirect_uri
            },
            'user': {
                'username': config.user.username,
                'email': config.user.email,
                'auto_auth': config.user.auto_auth
            },
            'security': {
                'encryption': config.use_encryption,
                'tpm': config.use_tpm
            }
        }
    
    def _update_config(self, body: Dict) -> Dict[str, Any]:
        """Update configuration."""
        config = self.config_manager.config
        
        # Update backend settings
        if 'backend' in body:
            backend = body['backend']
            if 'host' in backend:
                config.backend_host = backend['host']
            if 'port' in backend:
                config.backend_port = int(backend['port'])
            if 'tls' in backend:
                config.use_tls = bool(backend['tls'])
        
        # Update OAuth settings
        if 'oauth' in body:
            oauth = body['oauth']
            if 'scopes' in oauth:
                try:
                    self.config_manager.set_oauth_scopes(oauth['scopes'])
                except ValueError as e:
                    return {'error': str(e), 'status': 400}
        
        # Update user settings
        if 'user' in body:
            user = body['user']
            self.config_manager.set_user_credentials(
                username=user.get('username'),
                email=user.get('email'),
                auto_auth=user.get('auto_auth', False)
            )
        
        # Save config
        self.config_manager.save_config()
        
        self.log_event('info', 'Configuration updated')
        
        return {
            'success': True,
            'config': self._get_config()
        }
    
    def _get_oauth_status(self) -> Dict[str, Any]:
        """Get OAuth status."""
        config = self.config_manager.config
        
        return {
            'client_id': config.oauth.client_id,
            'scopes': config.oauth.scopes,
            'has_token': hasattr(self.api, '_current_token') and self.api._current_token is not None,
            'auto_auth': config.user.auto_auth,
            'redirect_uri': config.oauth.redirect_uri
        }
    
    def _refresh_oauth(self) -> Dict[str, Any]:
        """Refresh OAuth tokens."""
        try:
            if hasattr(self.api, 'refresh_window_token'):
                # Refresh for default window
                success = self.api.refresh_window_token(self.api.window_id)
                
                if success:
                    self.log_event('info', 'OAuth tokens refreshed')
                    return {'success': True, 'message': 'Tokens refreshed'}
                else:
                    return {'success': False, 'message': 'Failed to refresh tokens'}
            else:
                return {'error': 'API does not support token refresh', 'status': 400}
                
        except Exception as e:
            return {'error': str(e), 'status': 500}
    
    def _get_oauth_scopes(self) -> Dict[str, Any]:
        """Get valid OAuth scopes."""
        valid_scopes = [
            "openid",
            "https://www.googleapis.com/auth/userinfo.email",
            "https://www.googleapis.com/auth/userinfo.profile"
        ]
        
        return {
            'valid_scopes': valid_scopes,
            'current_scopes': self.config_manager.config.oauth.scopes
        }
    
    def _get_stats(self) -> Dict[str, Any]:
        """Get usage statistics."""
        stats = {
            'requests': 0,
            'errors': 0,
            'uptime': time.time() - getattr(self, '_start_time', time.time())
        }
        
        if self.windsurf_proxy:
            proxy_stats = self.windsurf_proxy.get_stats()
            stats['proxy'] = proxy_stats
        
        if hasattr(self.api, '_per_window_oauth'):
            oauth_status = self.api._per_window_oauth.get_status()
            stats['oauth'] = oauth_status
        
        return stats
    
    def _get_logs(self, query_params: Dict) -> Dict[str, Any]:
        """Get recent logs."""
        level = query_params.get('level')
        limit = int(query_params.get('limit', 100))
        
        filtered_logs = self._logs
        
        if level:
            filtered_logs = [log for log in filtered_logs if log['level'] == level]
        
        # Return last N logs
        filtered_logs = filtered_logs[-limit:]
        
        return {
            'logs': filtered_logs,
            'total': len(self._logs),
            'filtered': len(filtered_logs)
        }
    
    def _start_proxy(self) -> Dict[str, Any]:
        """Start the Windsurf proxy."""
        if not self.windsurf_proxy:
            from .windsurf_proxy import WindsurfProxyServer
            self.windsurf_proxy = WindsurfProxyServer(self.api)
        
        if self.windsurf_proxy.start(blocking=False):
            self.log_event('info', 'Windsurf proxy started')
            return {
                'success': True,
                'proxy_url': f"http://{self.windsurf_proxy.host}:{self.windsurf_proxy.port}"
            }
        else:
            return {'success': False, 'message': 'Failed to start proxy'}
    
    def _stop_proxy(self) -> Dict[str, Any]:
        """Stop the Windsurf proxy."""
        if self.windsurf_proxy:
            self.windsurf_proxy.stop()
            self.log_event('info', 'Windsurf proxy stopped')
            return {'success': True}
        else:
            return {'success': False, 'message': 'Proxy not running'}
    
    def _get_proxy_status(self) -> Dict[str, Any]:
        """Get proxy status."""
        if self.windsurf_proxy:
            return self.windsurf_proxy.get_stats()
        else:
            return {'running': False}
    
    def _get_windows(self) -> Dict[str, Any]:
        """Get registered windows."""
        if hasattr(self.api, 'list_registered_windows'):
            windows = self.api.list_registered_windows()
            return {'windows': windows, 'count': len(windows)}
        else:
            return {'windows': [], 'count': 0}
    
    def _launch_window_auth(self, window_id: str) -> Dict[str, Any]:
        """Launch OAuth for a window."""
        if hasattr(self.api, 'launch_auth_for_window'):
            success = self.api.launch_auth_for_window(window_id)
            
            if success:
                self.log_event('info', f'Auth launched for window: {window_id}')
                return {'success': True, 'window_id': window_id}
            else:
                return {'success': False, 'message': f'Failed to launch auth for {window_id}'}
        else:
            return {'error': 'API does not support per-window auth', 'status': 400}
    
    def _get_window_token(self, window_id: str) -> Dict[str, Any]:
        """Get token status for a window."""
        if hasattr(self.api, 'get_window_token'):
            token = self.api.get_window_token(window_id)
            
            return {
                'window_id': window_id,
                'has_token': token is not None,
                'valid': token.is_valid if token else False,
                'expires_in': token.expires_in if token else None
            }
        else:
            return {'error': 'API does not support per-window tokens', 'status': 400}
    
    def _unregister_window(self, window_id: str) -> Dict[str, Any]:
        """Unregister a window."""
        if hasattr(self.api, 'unregister_window_auth'):
            success = self.api.unregister_window_auth(window_id)
            
            if success:
                self.log_event('info', f'Window unregistered: {window_id}')
                return {'success': True, 'window_id': window_id}
            else:
                return {'success': False, 'message': f'Window not found: {window_id}'}
        else:
            return {'error': 'API does not support window management', 'status': 400}
    
    def _change_password(self, body: Dict) -> Dict[str, Any]:
        """Change encryption password."""
        old_password = body.get('old_password')
        new_password = body.get('new_password')
        
        if not old_password or not new_password:
            return {'error': 'Missing old_password or new_password', 'status': 400}
        
        try:
            self.config_manager.change_password(old_password, new_password)
            self.log_event('info', 'Password changed successfully')
            return {'success': True, 'message': 'Password changed'}
        except Exception as e:
            return {'error': str(e), 'status': 500}
    
    def _reset_config(self) -> Dict[str, Any]:
        """Reset configuration."""
        try:
            success = self.config_manager.reset_config()
            
            if success:
                self.log_event('warning', 'Configuration reset')
                return {
                    'success': True,
                    'message': 'Configuration reset. Default password: change_me_now'
                }
            else:
                return {'success': False, 'message': 'Reset cancelled'}
        except Exception as e:
            return {'error': str(e), 'status': 500}
    
    def _get_health(self) -> Dict[str, Any]:
        """Get health status."""
        return {
            'status': 'healthy',
            'timestamp': time.time(),
            'checks': {
                'api': 'connected' if (hasattr(self.api, '_connected') and self.api._connected) else 'disconnected',
                'proxy': 'running' if (self.windsurf_proxy and self.windsurf_proxy.is_running()) else 'stopped',
                'config': 'ok'
            }
        }
    
    def _serve_dashboard(self) -> Dict[str, Any]:
        """Serve dashboard HTML."""
        html = self._generate_dashboard_html()
        return {'html': html, 'content_type': 'text/html'}
    
    def _serve_static(self, path: str) -> Dict[str, Any]:
        """Serve static assets."""
        # For now, return empty - could serve CSS/JS files
        return {'content': '', 'content_type': 'text/plain'}
    
    def _generate_dashboard_html(self) -> str:
        """Generate dashboard HTML."""
        return '''<!DOCTYPE html>
<html>
<head>
    <title>HIGHGRAVITY API Dashboard</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: #1a1a2e;
            color: #eee;
            line-height: 1.6;
        }
        .header {
            background: #16213e;
            padding: 20px;
            border-bottom: 2px solid #e94560;
        }
        .header h1 {
            color: #e94560;
            font-size: 24px;
        }
        .container {
            max-width: 1200px;
            margin: 0 auto;
            padding: 20px;
        }
        .grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 20px;
            margin-top: 20px;
        }
        .card {
            background: #16213e;
            border-radius: 8px;
            padding: 20px;
            border: 1px solid #0f3460;
        }
        .card h3 {
            color: #e94560;
            margin-bottom: 15px;
            font-size: 18px;
        }
        .feature-toggle {
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding: 10px 0;
            border-bottom: 1px solid #0f3460;
        }
        .feature-toggle:last-child {
            border-bottom: none;
        }
        .toggle {
            width: 50px;
            height: 26px;
            background: #333;
            border-radius: 13px;
            position: relative;
            cursor: pointer;
            transition: background 0.3s;
        }
        .toggle.active {
            background: #e94560;
        }
        .toggle::after {
            content: '';
            position: absolute;
            width: 22px;
            height: 22px;
            background: white;
            border-radius: 50%;
            top: 2px;
            left: 2px;
            transition: transform 0.3s;
        }
        .toggle.active::after {
            transform: translateX(24px);
        }
        .btn {
            background: #e94560;
            color: white;
            border: none;
            padding: 10px 20px;
            border-radius: 5px;
            cursor: pointer;
            font-size: 14px;
            margin: 5px;
        }
        .btn:hover {
            background: #c73e54;
        }
        .btn-secondary {
            background: #0f3460;
        }
        .btn-secondary:hover {
            background: #1a4a7a;
        }
        .status {
            display: inline-block;
            padding: 5px 10px;
            border-radius: 3px;
            font-size: 12px;
            font-weight: bold;
        }
        .status.ok { background: #28a745; }
        .status.warning { background: #ffc107; color: #000; }
        .status.error { background: #dc3545; }
        .log-entry {
            font-family: monospace;
            font-size: 12px;
            padding: 8px;
            border-bottom: 1px solid #0f3460;
        }
        .log-entry.info { color: #17a2b8; }
        .log-entry.warning { color: #ffc107; }
        .log-entry.error { color: #dc3545; }
        input[type="text"], input[type="password"] {
            background: #0f3460;
            border: 1px solid #1a4a7a;
            color: white;
            padding: 8px;
            border-radius: 4px;
            width: 100%;
            margin: 5px 0;
        }
        .section {
            margin-top: 30px;
        }
        .section h2 {
            color: #e94560;
            margin-bottom: 15px;
        }
    </style>
</head>
<body>
    <div class="header">
        <h1>🚀 HIGHGRAVITY API Dashboard</h1>
        <p>Windsurf Proxy & Feature Control</p>
    </div>
    
    <div class="container">
        <div class="grid">
            <div class="card">
                <h3>System Status</h3>
                <div id="status-container">
                    <p>API: <span id="api-status" class="status">Loading...</span></p>
                    <p>Proxy: <span id="proxy-status" class="status">Loading...</span></p>
                    <p>Uptime: <span id="uptime">-</span></p>
                </div>
                <button class="btn" onclick="refreshStatus()">Refresh</button>
            </div>
            
            <div class="card">
                <h3>Feature Toggles</h3>
                <div id="features-container">
                    <div class="feature-toggle">
                        <span>Per-Window Auth</span>
                        <div class="toggle" id="toggle-auth" onclick="toggleFeature('per_window_auth')"></div>
                    </div>
                    <div class="feature-toggle">
                        <span>Telemetry</span>
                        <div class="toggle" id="toggle-telemetry" onclick="toggleFeature('telemetry')"></div>
                    </div>
                    <div class="feature-toggle">
                        <span>Evasion</span>
                        <div class="toggle" id="toggle-evasion" onclick="toggleFeature('evasion')"></div>
                    </div>
                    <div class="feature-toggle">
                        <span>Limit Monitoring</span>
                        <div class="toggle" id="toggle-limits" onclick="toggleFeature('limit_monitoring')"></div>
                    </div>
                </div>
            </div>
            
            <div class="card">
                <h3>Proxy Control</h3>
                <p>URL: <code id="proxy-url">-</code></p>
                <div id="proxy-controls">
                    <button class="btn" onclick="startProxy()">Start Proxy</button>
                    <button class="btn btn-secondary" onclick="stopProxy()">Stop Proxy</button>
                </div>
                <div style="margin-top: 15px;">
                    <h4>Proxy Stats</h4>
                    <p>Requests: <span id="proxy-requests">0</span></p>
                    <p>Errors: <span id="proxy-errors">0</span></p>
                </div>
            </div>
            
            <div class="card">
                <h3>OAuth Management</h3>
                <p>Client ID: <code id="oauth-client">-</code></p>
                <p>Has Token: <span id="oauth-token" class="status">-</span></p>
                <div>
                    <button class="btn" onclick="refreshOAuth()">Refresh Tokens</button>
                    <button class="btn btn-secondary" onclick="showScopes()">View Scopes</button>
                </div>
            </div>
        </div>
        
        <div class="section">
            <h2>Recent Logs</h2>
            <div class="card" id="logs-container" style="max-height: 300px; overflow-y: auto;">
                <p>Loading logs...</p>
            </div>
            <button class="btn" onclick="refreshLogs()" style="margin-top: 10px;">Refresh Logs</button>
        </div>
        
        <div class="section">
            <h2>Security</h2>
            <div class="grid">
                <div class="card">
                    <h3>Change Password</h3>
                    <input type="password" id="old-password" placeholder="Current Password">
                    <input type="password" id="new-password" placeholder="New Password">
                    <button class="btn" onclick="changePassword()">Change Password</button>
                </div>
                <div class="card">
                    <h3>Configuration</h3>
                    <button class="btn" onclick="exportConfig()">Export Config</button>
                    <button class="btn btn-secondary" onclick="resetConfig()">Reset Config</button>
                    <p style="margin-top: 10px; font-size: 12px; color: #ffc107;">
                        ⚠️ Reset requires typing "DELETE" to confirm
                    </p>
                </div>
            </div>
        </div>
    </div>
    
    <script>
        // Dashboard JavaScript
        const API_BASE = '';
        
        async function apiRequest(method, endpoint, body = null) {
            const options = {
                method: method,
                headers: { 'Content-Type': 'application/json' }
            };
            if (body) options.body = JSON.stringify(body);
            
            const response = await fetch(`${API_BASE}/api/${endpoint}`, options);
            return response.json();
        }
        
        async function refreshStatus() {
            const status = await apiRequest('GET', 'status');
            
            document.getElementById('api-status').textContent = status.api_connected ? 'Connected' : 'Disconnected';
            document.getElementById('api-status').className = 'status ' + (status.api_connected ? 'ok' : 'error');
            
            document.getElementById('proxy-status').textContent = status.proxy_running ? 'Running' : 'Stopped';
            document.getElementById('proxy-status').className = 'status ' + (status.proxy_running ? 'ok' : 'warning');
        }
        
        async function loadFeatures() {
            const features = await apiRequest('GET', 'features');
            
            document.getElementById('toggle-auth').className = 'toggle ' + (features.per_window_auth ? 'active' : '');
            document.getElementById('toggle-telemetry').className = 'toggle ' + (features.telemetry ? 'active' : '');
            document.getElementById('toggle-evasion').className = 'toggle ' + (features.evasion ? 'active' : '');
            document.getElementById('toggle-limits').className = 'toggle ' + (features.limit_monitoring ? 'active' : '');
        }
        
        async function toggleFeature(feature) {
            const current = document.getElementById('toggle-' + feature.replace('_', '-')).classList.contains('active');
            const body = {};
            body[feature] = !current;
            
            await apiRequest('POST', 'features', body);
            loadFeatures();
        }
        
        async function startProxy() {
            const result = await apiRequest('POST', 'proxy/start');
            alert(result.success ? 'Proxy started!' : 'Failed: ' + result.message);
            refreshStatus();
        }
        
        async function stopProxy() {
            const result = await apiRequest('POST', 'proxy/stop');
            alert(result.success ? 'Proxy stopped!' : 'Failed: ' + result.message);
            refreshStatus();
        }
        
        async function refreshOAuth() {
            const result = await apiRequest('POST', 'oauth/refresh');
            alert(result.success ? 'Tokens refreshed!' : 'Failed: ' + result.message);
        }
        
        async function showScopes() {
            const scopes = await apiRequest('GET', 'oauth/scopes');
            alert('Valid scopes: ' + scopes.valid_scopes.join(', '));
        }
        
        async function refreshLogs() {
            const logs = await apiRequest('GET', 'logs?limit=50');
            const container = document.getElementById('logs-container');
            
            if (logs.logs.length === 0) {
                container.innerHTML = '<p>No logs available</p>';
                return;
            }
            
            container.innerHTML = logs.logs.map(log => {
                const time = new Date(log.timestamp * 1000).toLocaleTimeString();
                return `<div class="log-entry ${log.level}">[${time}] ${log.level.toUpperCase()}: ${log.message}</div>`;
            }).join('');
        }
        
        async function changePassword() {
            const oldPass = document.getElementById('old-password').value;
            const newPass = document.getElementById('new-password').value;
            
            if (!oldPass || !newPass) {
                alert('Please enter both passwords');
                return;
            }
            
            const result = await apiRequest('POST', 'security/change-password', {
                old_password: oldPass,
                new_password: newPass
            });
            
            alert(result.success ? 'Password changed!' : 'Failed: ' + result.error);
        }
        
        async function resetConfig() {
            const confirm = prompt('Type "DELETE" to confirm configuration reset:');
            if (confirm !== 'DELETE') {
                alert('Reset cancelled');
                return;
            }
            
            const result = await apiRequest('POST', 'security/reset');
            alert(result.success ? result.message : 'Failed: ' + result.error);
        }
        
        async function exportConfig() {
            const config = await apiRequest('GET', 'config');
            const blob = new Blob([JSON.stringify(config, null, 2)], { type: 'application/json' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = 'highgravity_config.json';
            a.click();
        }
        
        // Load initial data
        refreshStatus();
        loadFeatures();
        refreshLogs();
        
        // Auto-refresh
        setInterval(() => {
            refreshStatus();
            refreshLogs();
        }, 5000);
    </script>
</body>
</html>'''


class DashboardServer:
    """HTTP server providing dashboard and REST API."""
    
    def __init__(self, highgravity_api, windsurf_proxy=None, 
                 host: str = 'localhost', port: int = 8080):
        self.api = highgravity_api
        self.windsurf_proxy = windsurf_proxy
        self.host = host
        self.port = port
        self.handler = DashboardHandler(highgravity_api, windsurf_proxy)
        self._server = None
        self._running = False
        self._thread = None
        self._start_time = time.time()
    
    def start(self, blocking: bool = False):
        """Start the dashboard server."""
        if self._running:
            return True
        
        try:
            self._server = socketserver.TCPServer(
                (self.host, self.port),
                self._create_handler_class()
            )
            self._running = True
            
            if blocking:
                print(f"Dashboard running at http://{self.host}:{self.port}/dashboard")
                self._server.serve_forever()
            else:
                self._thread = threading.Thread(target=self._server.serve_forever)
                self._thread.daemon = True
                self._thread.start()
                print(f"Dashboard started at http://{self.host}:{self.port}/dashboard")
            
            return True
            
        except Exception as e:
            print(f"Failed to start dashboard: {e}")
            return False
    
    def stop(self):
        """Stop the dashboard server."""
        if self._server:
            self._server.shutdown()
            self._server.server_close()
        
        if self._thread:
            self._thread.join(timeout=5)
        
        self._running = False
        print("Dashboard stopped")
    
    def is_running(self) -> bool:
        """Check if server is running."""
        return self._running
    
    def get_url(self) -> str:
        """Get dashboard URL."""
        return f"http://{self.host}:{self.port}/dashboard"
    
    def _create_handler_class(self):
        """Create HTTP request handler class."""
        handler = self.handler
        
        class DashboardHTTPHandler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self._handle_request('GET')
            
            def do_POST(self):
                self._handle_request('POST')
            
            def _handle_request(self, method):
                try:
                    # Parse URL
                    parsed = urlparse(self.path)
                    path = parsed.path
                    query_params = parse_qs(parsed.query)
                    
                    # Parse body for POST
                    body = None
                    if method == 'POST':
                        content_length = int(self.headers.get('Content-Length', 0))
                        if content_length > 0:
                            body_data = self.rfile.read(content_length)
                            try:
                                body = json.loads(body_data.decode('utf-8'))
                            except json.JSONDecodeError:
                                body = {}
                    
                    # Handle request
                    response = handler.handle_request(method, path, query_params, body)
                    
                    # Check if response is HTML
                    if isinstance(response, dict) and 'html' in response:
                        self._send_response(200, response['html'], response.get('content_type', 'text/html'))
                    elif isinstance(response, dict) and 'content' in response:
                        self._send_response(200, response['content'], response.get('content_type', 'text/plain'))
                    else:
                        # JSON response
                        status_code = response.pop('status', 200) if isinstance(response, dict) else 200
                        self._send_json_response(status_code, response)
                        
                except Exception as e:
                    self._send_json_response(500, {'error': str(e)})
            
            def _send_response(self, status_code, content, content_type):
                self.send_response(status_code)
                self.send_header('Content-Type', content_type)
                self.end_headers()
                self.wfile.write(content.encode() if isinstance(content, str) else content)
            
            def _send_json_response(self, status_code, data):
                self._send_response(status_code, json.dumps(data), 'application/json')
            
            def log_message(self, format, *args):
                pass
        
        return DashboardHTTPHandler


# Global dashboard instance
_global_dashboard = None


def get_dashboard(highgravity_api=None, windsurf_proxy=None, port: int = 8080):
    """Get global dashboard instance."""
    global _global_dashboard
    if _global_dashboard is None and highgravity_api is not None:
        _global_dashboard = DashboardServer(highgravity_api, windsurf_proxy, port=port)
    return _global_dashboard


def setup_dashboard(highgravity_api, windsurf_proxy=None, port: int = 8080) -> DashboardServer:
    """Setup and start dashboard server."""
    dashboard = DashboardServer(highgravity_api, windsurf_proxy, port=port)
    dashboard.start(blocking=False)
    return dashboard

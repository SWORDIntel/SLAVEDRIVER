# HIGHGRAVITY API Windsurf Proxy Documentation

## Overview

The HIGHGRAVITY API Windsurf Proxy enables Windsurf IDE to route API calls through the HIGHGRAVITY API to the Antigravity backend, providing advanced features like evasion, telemetry, rate limit bypass, and per-window OAuth authentication.

## Architecture

```
Windsurf IDE → Windsurf Proxy → HIGHGRAVITY API → Antigravity Backend
                    ↓
              [Evasion, Telemetry, Rate Limit Bypass]
```

## Components

### 1. WindsurfProxyHandler
Handles incoming API requests from Windsurf and routes them through HIGHGRAVITY API.

**Supported Endpoints:**
- `generateContent` - Content generation with evasion
- `streamGenerateContent` - Streaming content generation
- `countTokens` - Token counting
- `embedContent` - Content embedding
- `batchEmbedContents` - Batch embedding

### 2. WindsurfProxyServer
HTTP server that listens for Windsurf API calls.

**Default Configuration:**
- Host: `localhost`
- Port: `9999`
- Health Endpoint: `/health`

### 3. WindsurfIntegration
High-level integration layer managing the proxy lifecycle.

## Quick Start

### Basic Setup

```python
from highgravity_api import (
    EnhancedStandaloneHighGravityAPI,
    setup_windsurf_proxy
)

# Create HIGHGRAVITY API instance
api = EnhancedStandaloneHighGravityAPI()

# Start Windsurf proxy
proxy = setup_windsurf_proxy(api, port=9999)

# Proxy is now running on http://localhost:9999
```

### Configure Windsurf

In Windsurf settings, set the API endpoint to:
```
http://localhost:9999
```

## Features

### Evasion Engine
Automatically applies evasion techniques to requests:
- Request mutation
- Routing proof generation
- Token rotation
- Request timing randomization

### Telemetry System
Logs all API interactions:
- Request/response logging
- Performance metrics
- Error tracking
- Usage analytics

### Rate Limit Bypass
Handles rate limiting automatically:
- Token pooling and rotation
- Request throttling
- Limit monitoring
- Smart retry logic

### Per-Window OAuth
Authenticates each Windsurf window separately:
- Independent OAuth flows per window
- Token isolation
- Fast window switching
- Secure credential storage

## Configuration

### StandaloneConfig Options

```python
from highgravity_api.standalone_config import StandaloneConfig

config = StandaloneConfig(
    backend_host="daily-cloudcode-pa.googleapis.com",
    backend_port=443,
    use_tls=True,
    
    # Feature toggles
    enable_per_window_auth=True,
    enable_telemetry=True,
    enable_evasion=True,
    enable_limit_monitoring=True,
    
    # OAuth settings
    auto_acquire_token=True,
    token_refresh_threshold=300
)
```

### Secure Configuration

```python
from highgravity_api.secure_config import SecureConfigManager

# Initialize secure config
config_manager = SecureConfigManager()

# Set valid OAuth scopes
config_manager.set_oauth_scopes([
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile"
])

# Enable encryption
config_manager.config.use_encryption = True
config_manager.save_config()
```

## API Endpoints

### Proxy Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/*` | POST | Proxy any Windsurf API call |
| `/health` | GET | Health check and statistics |

### Control Endpoints (Dashboard)

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/status` | GET | System status |
| `/api/features` | GET | Feature toggles |
| `/api/features` | POST | Update features |
| `/api/config` | GET | Current configuration |
| `/api/config` | POST | Update configuration |
| `/api/oauth` | GET | OAuth status |
| `/api/oauth/refresh` | POST | Refresh OAuth tokens |
| `/api/stats` | GET | Usage statistics |
| `/api/logs` | GET | Recent logs |
| `/api/proxy/start` | POST | Start proxy server |
| `/api/proxy/stop` | POST | Stop proxy server |
| `/api/windows` | GET | List registered windows |
| `/api/windows/:id/auth` | POST | Launch auth for window |

## Usage Examples

### Example 1: Basic Proxy Setup

```python
from highgravity_api import EnhancedStandaloneHighGravityAPI, setup_windsurf_proxy

# Create API with all features enabled
api = EnhancedStandaloneHighGravityAPI(
    window_id="windsurf_main",
    enable_per_window_auth=True
)

# Connect to backend
api.connect()

# Setup and start proxy
proxy = setup_windsurf_proxy(api, port=9999)

print(f"Proxy running on http://{proxy.host}:{proxy.port}")
```

### Example 2: Dual Backend Configuration

```python
from highgravity_api import WindsurfIntegration

# Create integration
integration = WindsurfIntegration(api, enable_proxy=True)
integration.initialize()

# Get dual backend config
config = integration.configure_windsurf_settings()
print(json.dumps(config, indent=2))
```

### Example 3: Health Monitoring

```python
import requests

# Check proxy health
response = requests.get("http://localhost:9999/health")
health = response.json()

print(f"Status: {health['status']}")
print(f"Requests: {health['proxy_stats']['request_count']}")
print(f"Errors: {health['proxy_stats']['error_count']}")
```

## Dashboard Control

### Web Dashboard

Access the web dashboard at:
```
http://localhost:9999/dashboard
```

**Features:**
- Toggle features on/off
- View real-time statistics
- Monitor OAuth status
- Control proxy server
- View logs
- Manage window authentication

### REST API Control

```bash
# Get status
curl http://localhost:9999/api/status

# Enable evasion
curl -X POST http://localhost:9999/api/features \
  -H "Content-Type: application/json" \
  -d '{"evasion": true}'

# Refresh OAuth tokens
curl -X POST http://localhost:9999/api/oauth/refresh

# Get statistics
curl http://localhost:9999/api/stats
```

## Security

### Encrypted Configuration

```python
from highgravity_api.secure_config import SecureConfigManager

config_manager = SecureConfigManager()
config_manager.config.use_encryption = True
config_manager.save_config()
```

### Password Recovery

If you forget the master password, use the recovery phrase:
```
iamstupid
```

This will:
1. Backup current configuration
2. Reset to default password: `change_me_now`
3. Require immediate password change

### TPM Support

Enable TPM for hardware-backed security:
```python
config_manager.config.use_tpm = True
config_manager.save_config()
```

## Troubleshooting

### Invalid OAuth Scope Error

**Problem:** `Error 400: invalid_scope`

**Solution:** Use only valid OAuth scopes:
```python
valid_scopes = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile"
]
```

### Proxy Not Starting

**Problem:** `Failed to start Windsurf Proxy`

**Solution:** Check if port 9999 is already in use:
```bash
lsof -i :9999
```

Change port:
```python
proxy = setup_windsurf_proxy(api, port=9998)
```

### Authentication Failures

**Problem:** OAuth tokens not working

**Solution:** 
1. Check OAuth configuration
2. Verify scopes are valid
3. Refresh tokens manually
4. Re-authenticate specific windows

### Rate Limiting

**Problem:** Hitting rate limits frequently

**Solution:**
1. Enable rate limit monitoring
2. Increase token pool size
3. Enable evasion techniques
4. Use per-window authentication

## Advanced Usage

### Custom Request Handlers

```python
from highgravity_api.windsurf_proxy import WindsurfProxyHandler

class CustomHandler(WindsurfProxyHandler):
    def _handle_generate_content(self, data, headers):
        # Custom preprocessing
        data = self.preprocess(data)
        
        # Call parent handler
        response = super()._handle_generate_content(data, headers)
        
        # Custom postprocessing
        return self.postprocess(response)

# Use custom handler
proxy = WindsurfProxyServer(api, handler_class=CustomHandler)
```

### Event Hooks

```python
# Register event hooks
api._telemetry.register_hook('request', lambda event: print(f"Request: {event}"))
api._telemetry.register_hook('response', lambda event: print(f"Response: {event}"))
api._telemetry.register_hook('error', lambda event: print(f"Error: {event}"))
```

## Performance Tuning

### Connection Pooling

```python
config = StandaloneConfig(
    connection_pool_size=20,
    connection_timeout=30,
    max_retries=3
)
```

### Caching

```python
# Enable response caching
api._backend_client.enable_caching(ttl=300)
```

### Request Batching

```python
# Batch multiple requests
batch = api.create_batch()
batch.add_request('generateContent', data1)
batch.add_request('generateContent', data2)
responses = batch.execute()
```

## Integration with CI/CD

### Environment Variables

```bash
export HIGHGRAVITY_BACKEND_HOST="daily-cloudcode-pa.googleapis.com"
export HIGHGRAVITY_PROXY_PORT=9999
export HIGHGRAVITY_ENABLE_EVASION=true
export HIGHGRAVITY_ENABLE_TELEMETRY=true
export HIGHGRAVITY_CONFIG_FILE="/etc/highgravity/config.json"
```

### Docker Deployment

```dockerfile
FROM python:3.11

WORKDIR /app
COPY . .
RUN pip install -r requirements.txt

EXPOSE 9999
CMD ["python", "-m", "highgravity_api.windsurf_proxy"]
```

## License

This project is licensed under the MIT License.

## Support

For issues and feature requests, please use the GitHub issue tracker.

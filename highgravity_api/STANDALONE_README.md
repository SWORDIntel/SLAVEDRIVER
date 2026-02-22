# Standalone HIGHGRAVITY API

Production-grade Python API that works **without Antigravity**.

## Overview

The Standalone HIGHGRAVITY API provides all the same capabilities as the original API but doesn't require Antigravity to be installed or running:

- **Direct Backend Connection** - Connects directly to Google's CloudCode API
- **Automated OAuth** - Browser-based token acquisition when needed
- **Local LSP Server** - Emulates LSP protocol locally
- **All Evasion Tactics** - Full evasion engine preserved
- **Telemetry & Monitoring** - Complete traffic capture and limit tracking
- **Routing Proof** - Verifiable command execution traces

## Quick Start

```python
from highgravity_api import StandaloneHighGravityAPI

# Auto-acquire OAuth token and connect
api = StandaloneHighGravityAPI(auto_acquire_token=True)
api.connect()

# Send LSP request (routed through local server to backend)
response = api.lsp_call('textDocument/completion', {
    'textDocument': {'uri': 'file:///test.py'},
    'position': {'line': 0, 'character': 0}
})

# Direct backend call
backend_response = api.backend_call(
    service="google.internal.cloud.code.v1internal.CloudCode",
    method="GetUserStatus"
)

# Get routing proof
proof = api.get_routing_proof('textDocument/completion', {...})
print(f"Routed: {' -> '.join(proof.routing_chain)}")

api.disconnect()
```

## Installation

No installation needed - the standalone API is part of HIGHGRAVITY:

```python
import sys
sys.path.insert(0, '/run/media/john/593d876a-4036-4255-bd45-33baba503068/DSMILSystem/tools/HIGHGRAVITY')

from highgravity_api import StandaloneHighGravityAPI
```

## Key Differences from Original API

| Feature | Original API | Standalone API |
|---------|---------------|----------------|
| **Antigravity Required** | Yes (auto-discovery) | No |
| **OAuth Token** | Extracted from state DB | Acquired via browser flow |
| **LSP Server** | Antigravity's LS process | Local emulation |
| **Backend Connection** | Via Antigravity proxy | Direct to Google |
| **Setup Time** | ~5s (discovery) | ~30s (OAuth flow) |
| **Portability** | Requires Antigravity | Anywhere with internet |

## OAuth Token Management

### Automatic Acquisition

```python
# Browser will open for OAuth authentication
api = StandaloneHighGravityAPI(auto_acquire_token=True)
api.connect()
# Token automatically acquired and stored
```

### Manual Token

```python
# Use existing OAuth token
api = StandaloneHighGravityAPI(
    oauth_token="ya29.a0ATkoCc5RlK6Xe...",
    auto_acquire_token=False
)
```

### Token Storage

Tokens are automatically stored in `~/.highgravity_tokens.json` with secure permissions:

```json
{
  "access_token": "ya29.a0ATkoCc5RlK6Xe...",
  "token_type": "Bearer",
  "expires_in": 3600,
  "refresh_token": "...",
  "obtained_at": 1699999999.0
}
```

## Configuration

### Basic Configuration

```python
from highgravity_api import StandaloneConfig

config = StandaloneConfig(
    backend_host="daily-cloudcode-pa.googleapis.com",
    auto_acquire_token=True,
    enable_evasion=True,
    enable_telemetry=True,
    enable_limit_monitoring=True,
)

api = StandaloneHighGravityAPI(config=config)
```

### OAuth Configuration

```python
from highgravity_api import OAuthConfig

oauth_config = OAuthConfig(
    client_id="77185425430.apps.googleusercontent.com",
    scopes=["openid", "email", "profile", "https://www.googleapis.com/auth/cloudcode"],
    redirect_uri="http://localhost:8080/callback",
    token_file="my_tokens.json"
)

config = StandaloneConfig(oauth=oauth_config)
```

### Environment Variables

```bash
export HIGHGRAVITY_BACKEND_HOST="daily-cloudcode-pa.googleapis.com"
export HIGHGRAVITY_OAUTH_TOKEN="ya29.a0ATkoCc5RlK6Xe..."
export HIGHGRAVITY_AUTO_ACQUIRE_TOKEN="true"
export HIGHGRAVITY_TOKEN_STORAGE="~/.highgravity_tokens.json"
```

```python
# Load from environment
config = StandaloneConfig.from_env_vars()
api = StandaloneHighGravityAPI(config=config)
```

## Examples

See `examples/` directory:

- **`standalone_basic.py`** - Basic usage with auto token acquisition
- **`direct_backend.py`** - Direct gRPC calls to CloudCode API
- **`oauth_flow_demo.py`** - OAuth token management examples

Run examples:

```bash
cd /run/media/john/593d876a-4036-4255-bd45-33baba503068/DSMILSystem/tools/HIGHGRAVITY

python3 -m highgravity_api.examples.standalone_basic
python3 -m highgravity_api.examples.direct_backend
python3 -m highgravity_api.examples.oauth_flow_demo
```

## Architecture

```
StandaloneHighGravityAPI
├── OAuthTokenManager (browser flow, storage, refresh)
├── DirectBackendClient (gRPC to Google)
├── LocalLSPServer (JSON-RPC emulation)
├── StandaloneRoutingManager (proof generation)
├── EvasionEngine (all 6 tactics)
├── TelemetrySystem (traffic capture)
└── LimitMonitor (quota tracking)
```

## OAuth Flow

1. **Authorization Request**
   - Opens browser with Google OAuth URL
   - Uses PKCE for security
   - Redirects to local HTTP server

2. **Authorization Code**
   - Local server captures callback
   - Extracts authorization code
   - Verifies state parameter

3. **Token Exchange**
   - Exchanges code for access token
   - Stores token securely
   - Sets up automatic refresh

## Backend Endpoints

Direct access to all CloudCode gRPC endpoints:

- `GetUserStatus` - User quota and tier
- `CompleteCode` - Code completion
- `GenerateCode` - Code generation
- `GenerateChat` - Chat completions
- `ListModelConfigs` - Available models
- `ListAgents` - Available agents
- And more...

## Error Handling

```python
try:
    api = StandaloneHighGravityAPI(auto_acquire_token=True)
    api.connect()
    
    response = api.lsp_call('textDocument/completion', {...})
    
except ConnectionError as e:
    print(f"Connection failed: {e}")
    # Check internet, OAuth flow completion
except Exception as e:
    print(f"Error: {e}")
finally:
    api.disconnect()
```

## Security

- **Token Storage**: Encrypted at rest with 0600 permissions
- **PKCE**: Proof Key for Code Exchange prevents interception
- **State Parameter**: Prevents CSRF attacks
- **HTTPS Only**: All backend communication uses TLS
- **Token Refresh**: Automatic refresh before expiry

## Performance

- **Connection Time**: ~2s to Google backend
- **LSP Latency**: +5-10ms overhead for local server
- **Token Refresh**: <1s
- **Memory Usage**: ~50MB (vs ~100MB with Antigravity)

## Troubleshooting

### "Failed to acquire token"
- Check internet connection
- Complete OAuth flow in browser
- Verify Google account has CloudCode access

### "Backend connection failed"
- Verify `daily-cloudcode-pa.googleapis.com` is reachable
- Check firewall/proxy settings
- Try with/without TLS

### "LSP server error"
- Check if port is available
- Verify local server started
- Check LSP request format

## Comparison with Original API

| Metric | Original | Standalone |
|--------|----------|-----------|
| **Setup Complexity** | High (Antigravity) | Low (browser only) |
| **Resource Usage** | High (Antigravity) | Low (Python only) |
| **Portability** | Low (specific setup) | High (any machine) |
| **Startup Time** | 5s | 30s (first time) |
| **Reliability** | Depends on Antigravity | Direct to Google |
| **Features** | 100% | 100% |

## License

Part of HIGHGRAVITY suite - Research purposes only.

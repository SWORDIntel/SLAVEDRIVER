# HIGHGRAVITY API Documentation

Production-grade Python API for Antigravity capabilities.

## Overview

The HIGHGRAVITY API provides a unified interface for external applications to:
- Communicate with Antigravity's LSP/gRPC endpoints
- Implement advanced evasion tactics for rate limit bypass
- Load-balance across multiple connections and tokens
- Monitor rate limits in real-time
- Capture detailed telemetry of all traffic
- Generate proof of command execution

## Installation

```bash
# The API is part of HIGHGRAVITY suite
# Ensure you're in the HIGHGRAVITY directory
cd /run/media/john/593d876a-4036-4255-bd45-33baba503068/DSMILSystem/tools/HIGHGRAVITY

# The API is a Python package, no installation needed
# Just import from highgravity_api
```

## Quick Start

```python
from highgravity_api import HighGravityAPI

# Auto-discover and connect
api = HighGravityAPI(auto_discover=True)
api.connect()

# Send LSP request with automatic evasion
response = api.lsp_call('textDocument/completion', {
    'textDocument': {'uri': 'file:///test.py'},
    'position': {'line': 0, 'character': 0}
})

# Get routing proof
proof = api.get_routing_proof('textDocument/completion', {...})
print(f"Command routed through: {' -> '.join(proof.routing_chain)}")

# Check rate limits
status = api.limit_monitor.check()
print(f"Remaining: {status.remaining}/{status.total}")

# Get telemetry stats
stats = api.telemetry.get_stats()
print(f"Requests: {stats['requests']}, Avg latency: {stats['avg_latency_ms']}ms")

# Cleanup
api.disconnect()
```

## Core Classes

### HighGravityAPI

Main interface for all API functionality.

```python
class HighGravityAPI:
    def __init__(self, auto_discover=False, lsp_host='127.0.0.1',
                 lsp_port=None, grpc_port=None, csrf_token=None,
                 api_key=None, evasion_config=None,
                 telemetry=True, limit_monitoring=True)
```

**Key Methods:**

- `discover()` - Auto-discover Antigravity language server
- `connect()` - Initialize all subsystems and establish connections
- `disconnect()` - Clean shutdown
- `lsp_call(method, params, timeout, apply_evasion)` - Send LSP request
- `grpc_call(service, method, body, timeout)` - Send gRPC request
- `send_completion(code, language, position)` - High-level completion
- `get_routing_proof(method, params)` - Get command routing proof
- `get_status()` - Get comprehensive API status

**Context Manager Support:**

```python
with HighGravityAPI(auto_discover=True) as api:
    response = api.lsp_call('initialize', {...})
```

### EvasionEngine

Manages all evasion tactics.

```python
# Configure evasion
evasion_config = {
    'jitter_enabled': True,
    'jitter_type': 'adaptive',  # gaussian, poisson, circadian
    'jitter_base_ms': 100,
    'load_balance_enabled': True,
    'connection_pool_min': 5,
    'connection_pool_max': 20,
    'traffic_shaping_enabled': True,
    'burst_size': 10,
    'burst_interval': 1.0,
    'base_rate_per_second': 100,
    'camouflage_enabled': True,
    'legitimate_ratio': 0.3,
    'payload_randomization': True,
    'session_rotation_enabled': True,
    'rotation_interval_seconds': 300,
    'workspace_count': 5,
}

api = HighGravityAPI(evasion_config=evasion_config)
```

**Tactics:**

1. **Adaptive Jitter** - Adjusts delays based on response times
2. **Connection Pool** - Load-balanced connection management
3. **Traffic Shaping** - Natural burst patterns and rate limiting
4. **Request Camouflage** - Mixes exploit requests with legitimate traffic
5. **Session Rotation** - Rotates workspace contexts and fingerprints
6. **Throttle Adaptation** - Dynamically adjusts rate based on throttling

### RoutingManager

Generates proof of command routing.

```python
# Get routing proof
proof = api.router.get_routing_proof('initialize', {...})

# Access proof details
print(proof.proof_id)              # Unique proof identifier
print(proof.total_latency_ms)      # Total round-trip time
print(proof.routing_chain)         # ['client', 'lsp_server', 'grpc_proxy', 'backend']
print(proof.latency_breakdown)     # Per-hop timing
print(proof.proof_signature)       # Verification signature

# Full trace with analysis
trace = api.router.trace_command('textDocument/completion', {...})
print(trace['trace_summary']['bottleneck'])
print(trace['recommendations'])
```

### TelemetrySystem

Captures comprehensive traffic telemetry.

```python
# Enable telemetry
api = HighGravityAPI(telemetry=True)

# Get statistics
stats = api.telemetry.get_stats()
# {
#   'requests': 100,
#   'responses': 98,
#   'errors': 2,
#   'avg_latency_ms': 150.5,
#   'requests_per_minute': 120.0,
#   'method_breakdown': {...}
# }

# Stream real-time events
for event in api.telemetry.stream_events():
    print(f"[{event.timestamp}] {event.event_type}: {event.method}")

# Export data
api.telemetry.export_json('telemetry.json', hours=24)
api.telemetry.export_csv('telemetry.csv', hours=24)

# Get summary
print(api.telemetry.get_summary())
```

### LimitMonitor

Monitors rate limits and predicts exhaustion.

```python
# Enable monitoring
api = HighGravityAPI(limit_monitoring=True)

# Check current limits
status = api.limit_monitor.check()
# {
#   'remaining': 15000,
#   'total': 16384,
#   'used': 1384,
#   'percent_used': 8.5,
#   'tier': 'free',
#   'time_until_reset_seconds': 43200
# }

# Set up alerts
api.limit_monitor.on_limit_warning(lambda s: print(f"Warning: {s.percent_used}% used"))
api.limit_monitor.on_limit_exhausted(lambda s: print("LIMIT EXHAUSTED!"))

# Get prediction
prediction = api.limit_monitor.predict_exhaustion_time()
# {
#   'avg_rate_per_minute': 50.5,
#   'minutes_until_exhaustion': 297.0,
#   'exhaustion_timestamp': 1699999999.0,
#   'confidence': 0.85
# }

# Get summary
print(api.limit_monitor.get_summary())
```

## Configuration

### APIConfig

```python
from highgravity_api import APIConfig

config = APIConfig(
    auto_discover=True,
    lsp_host='127.0.0.1',
    lsp_port=43353,
    grpc_port=40159,
    csrf_token='...',
    api_key='...',
    connect_timeout=5.0,
    request_timeout=30.0,
    evasion=EvasionConfig(...),
    telemetry=TelemetryConfig(...),
    monitoring=MonitorConfig(...)
)

# Save/load configuration
config.save('config.json')
config = APIConfig.from_file('config.json')
```

### EvasionConfig

```python
from highgravity_api import EvasionConfig

evasion = EvasionConfig(
    jitter_enabled=True,
    jitter_type='adaptive',
    jitter_base_ms=100,
    load_balance_enabled=True,
    connection_pool_min=5,
    connection_pool_max=20,
    traffic_shaping_enabled=True,
    burst_size=10,
    burst_interval=1.0,
    camouflage_enabled=True,
    legitimate_ratio=0.3,
    session_rotation_enabled=True,
    workspace_count=5,
)
```

## Examples

### Basic Usage

```python
from highgravity_api import HighGravityAPI

# Auto-discover and connect
api = HighGravityAPI(auto_discover=True)
api.connect()

# Send request
response = api.lsp_call('textDocument/completion', {
    'textDocument': {'uri': 'file:///test.py'},
    'position': {'line': 10, 'character': 5}
})

print(response)
api.disconnect()
```

### With Evasion

```python
api = HighGravityAPI(
    auto_discover=True,
    evasion_config={
        'jitter_type': 'adaptive',
        'load_balance_enabled': True,
        'camouflage_enabled': True,
        'legitimate_ratio': 0.3,
    }
)

api.connect()

# All requests automatically use evasion
for i in range(100):
    response = api.lsp_call('textDocument/completion', {...})
    time.sleep(api.evasion.throttle_controller.get_wait_time())

api.disconnect()
```

### Routing Proof

```python
api = HighGravityAPI(auto_discover=True)
api.connect()

# Execute and prove routing
proof = api.get_routing_proof('initialize', {
    'processId': os.getpid(),
    'clientInfo': {'name': 'my_app'},
    'rootUri': None,
    'capabilities': {}
})

print(f"Proof ID: {proof.proof_id}")
print(f"Routing: {' -> '.join(proof.routing_chain)}")
print(f"Latency: {proof.total_latency_ms:.1f}ms")

# Export proof
import json
with open('proof.json', 'w') as f:
    json.dump(proof.to_dict(), f, indent=2)

api.disconnect()
```

### Telemetry Streaming

```python
api = HighGravityAPI(auto_discover=True, telemetry=True)
api.connect()

# Stream events in real-time
print("Monitoring traffic for 30 seconds...")
start = time.time()

for event in api.telemetry.stream_events():
    if time.time() - start > 30:
        break
    
    print(f"[{event.timestamp:.3f}] {event.event_type.value}: {event.method}")
    
    if event.event_type == EventType.THROTTLE_DETECTED:
        print("  *** THROTTLE DETECTED ***")

# Get final stats
stats = api.telemetry.get_stats()
print(f"\nTotal requests: {stats['requests']}")
print(f"Throttles: {stats['throttles']}")

api.disconnect()
```

### Rate Limit Monitoring

```python
api = HighGravityAPI(auto_discover=True, limit_monitoring=True)
api.connect()

# Check limits
status = api.limit_monitor.check()
print(f"Remaining: {status.remaining}/{status.total}")

# Set up warning
api.limit_monitor.on_limit_warning(
    lambda s: print(f"WARNING: {s.percent_used:.1f}% of quota used!")
)

# Predict exhaustion
prediction = api.limit_monitor.predict_exhaustion_time()
if prediction:
    print(f"Quota will exhaust in {prediction['minutes_until_exhaustion']:.1f} minutes")
    print(f"At: {prediction['exhaustion_datetime']}")

# Keep running
while True:
    time.sleep(60)
    status = api.limit_monitor.check()
    if status.is_exhausted:
        print("Quota exhausted - stopping")
        break

api.disconnect()
```

## Advanced Usage

### Custom Evasion

```python
# Access individual evasion components
jitter = api.evasion.jitter
pool = api.evasion.connection_pool
shaper = api.evasion.traffic_shaper
camouflage = api.evasion.camouflage
rotator = api.evasion.session_rotator

# Manual jitter
jitter.add_response_time(200)  # Register response time
delay = jitter.get_delay()     # Get adaptive delay
time.sleep(delay / 1000)

# Manual connection selection
conn = pool.get_connection(strategy='least_loaded')

# Manual traffic shaping
if shaper.can_send():
    send_request()
else:
    wait_time = shaper.get_wait_time()
    time.sleep(wait_time)

# Manual camouflage
if camouflage.should_send_legitimate():
    method, params = camouflage.get_legitimate_request()
else:
    method = 'textDocument/completion'
    params = camouflage.randomize_payload(method, params)

# Manual session rotation
workspace = rotator.get_workspace()
fingerprint = rotator.get_session_fingerprint()
```

### Batch Operations

```python
# Send multiple requests efficiently
api = HighGravityAPI(auto_discover=True, evasion_config={
    'load_balance_enabled': True,
    'connection_pool_min': 10,
})
api.connect()

# Distribute across connection pool
requests = [
    ('textDocument/completion', {...}),
    ('textDocument/hover', {...}),
    ('textDocument/definition', {...}),
]

results = []
for method, params in requests:
    result = api.lsp_call(method, params)
    results.append(result)
    
    # Adaptive delay
    time.sleep(api.evasion.throttle_controller.get_wait_time())

api.disconnect()
```

## Error Handling

```python
from highgravity_api import HighGravityAPI

try:
    api = HighGravityAPI(auto_discover=True)
    api.connect()
    
    response = api.lsp_call('textDocument/completion', {...})
    
except ConnectionError as e:
    print(f"Connection failed: {e}")
    
except RuntimeError as e:
    print(f"API error: {e}")
    
finally:
    api.disconnect()
```

## Performance Tips

1. **Connection Pool**: Set `connection_pool_min` to 5-10 for high throughput
2. **Jitter**: Use 'adaptive' jitter for dynamic adjustment
3. **Batching**: Send requests in bursts followed by pauses
4. **Telemetry**: Disable telemetry (`telemetry=False`) for minimal overhead
5. **Evasion**: Disable unused tactics to reduce latency

## API Reference

See `examples/` directory for complete working examples:
- `basic_usage.py` - Basic API usage
- `evasion_demo.py` - All evasion tactics
- `telemetry_demo.py` - Telemetry capture
- `routing_proof_demo.py` - Command routing proof

## Troubleshooting

### "Could not discover language server"
- Ensure Antigravity is running
- Check process with: `ps aux | grep language_server`

### "No healthy connections available"
- Increase `connection_pool_min`
- Check LSP port with: `ss -tlnp | grep language_server`

### High latency
- Enable adaptive jitter
- Increase connection pool size
- Check network connectivity

### Rate limit exceeded
- Enable all evasion tactics
- Use adaptive rate limiting
- Monitor limits with `limit_monitor`

## License

Part of HIGHGRAVITY suite - Research purposes only.

# HIGHGRAVITY API

Production-grade Python API for external access to Antigravity capabilities.

## Features

- **Auto-Discovery**: Automatically finds Antigravity language server
- **LSP/gRPC Communication**: Full protocol support
- **Advanced Evasion**: 6 categories of evasion tactics
- **Load Balancing**: Connection pooling with health monitoring
- **Telemetry Capture**: Comprehensive traffic analysis
- **Limit Monitoring**: Real-time quota tracking with predictions
- **Routing Proof**: Verifiable command execution traces

## Quick Start

```python
from highgravity_api import HighGravityAPI

# Auto-discover and connect
api = HighGravityAPI(auto_discover=True)
api.connect()

# Send request with automatic evasion
response = api.lsp_call('textDocument/completion', {
    'textDocument': {'uri': 'file:///test.py'},
    'position': {'line': 0, 'character': 0}
})

# Get routing proof
proof = api.get_routing_proof('textDocument/completion', {...})
print(f"Routed: {' -> '.join(proof.routing_chain)}")

# Check limits
status = api.limit_monitor.check()
print(f"Remaining: {status.remaining}/{status.total}")

# Cleanup
api.disconnect()
```

## Installation

No installation needed - the API is part of HIGHGRAVITY:

```python
import sys
sys.path.insert(0, '/run/media/john/593d876a-4036-4255-bd45-33baba503068/DSMILSystem/tools/HIGHGRAVITY')

from highgravity_api import HighGravityAPI
```

## Package Structure

```
highgravity_api/
├── __init__.py          # Package exports
├── api.py               # HighGravityAPI main class
├── config.py            # Configuration classes
├── connection.py        # Connection pool & LSPConnection
├── routing.py           # RoutingManager & RoutingProof
├── evasion.py           # EvasionEngine & all tactics
├── telemetry.py         # TelemetrySystem & event capture
└── monitor.py           # LimitMonitor & LimitStatus

examples/
├── basic_usage.py       # Basic API usage
├── evasion_demo.py      # All evasion tactics demo
├── telemetry_demo.py    # Telemetry capture demo
└── routing_proof_demo.py # Command routing proof
```

## Core Components

### HighGravityAPI

Main interface with all capabilities:

```python
api = HighGravityAPI(
    auto_discover=True,           # Auto-find LS
    evasion_config={...},         # Evasion settings
    telemetry=True,             # Enable telemetry
    limit_monitoring=True,        # Monitor limits
)

api.connect()
response = api.lsp_call(method, params)
api.disconnect()
```

### EvasionEngine

6 evasion tactic categories:

1. **Adaptive Jitter** - Response-time based delays
2. **Connection Pool** - Load-balanced connections
3. **Traffic Shaping** - Natural burst patterns
4. **Request Camouflage** - Legitimate traffic mixing
5. **Session Rotation** - Workspace/fingerprint rotation
6. **Throttle Adaptation** - Dynamic rate adjustment

```python
api = HighGravityAPI(evasion_config={
    'jitter_type': 'adaptive',
    'connection_pool_min': 10,
    'camouflage_enabled': True,
    'legitimate_ratio': 0.3,
})
```

### RoutingManager

Generates proof of command execution:

```python
proof = api.get_routing_proof('initialize', {...})

print(proof.proof_id)              # Unique ID
print(proof.routing_chain)         # ['client', 'lsp', 'grpc', 'backend']
print(proof.latency_breakdown)     # Per-hop timing
print(proof.proof_signature)       # Verification
```

### TelemetrySystem

Captures all traffic:

```python
# Real-time streaming
for event in api.telemetry.stream_events():
    print(f"[{event.timestamp}] {event.method}")

# Statistics
stats = api.telemetry.get_stats()
print(f"Requests: {stats['requests']}")
print(f"Avg latency: {stats['avg_latency_ms']}ms")

# Export
api.telemetry.export_json('traffic.json')
```

### LimitMonitor

Monitors rate limits:

```python
status = api.limit_monitor.check()
print(f"Used: {status.percent_used:.1f}%")

# Predict exhaustion
prediction = api.limit_monitor.predict_exhaustion_time()
print(f"Exhaustion in: {prediction['minutes_until_exhaustion']:.1f} min")
```

## Examples

See `examples/` directory:

- **basic_usage.py** - Auto-discovery, LSP calls, status
- **evasion_demo.py** - All 6 evasion tactics demonstrated
- **telemetry_demo.py** - Event streaming, stats, export
- **routing_proof_demo.py** - Command routing verification

Run examples:

```bash
cd /run/media/john/593d876a-4036-4255-bd45-33baba503068/DSMILSystem/tools/HIGHGRAVITY

python3 -m highgravity_api.examples.basic_usage
python3 -m highgravity_api.examples.evasion_demo
python3 -m highgravity_api.examples.telemetry_demo
python3 -m highgravity_api.examples.routing_proof_demo
```

## Documentation

See [API_DOCUMENTATION.md](API_DOCUMENTATION.md) for complete reference:
- All classes and methods
- Configuration options
- Advanced usage patterns
- Troubleshooting guide

## Architecture

```
HighGravityAPI
├── ConnectionPool (load balancing)
├── RoutingManager (proof generation)
├── EvasionEngine (6 tactic categories)
├── TelemetrySystem (traffic capture)
└── LimitMonitor (quota tracking)
```

## Performance

- **Connection Pool**: 5-20 concurrent connections
- **Jitter Overhead**: <10ms per request
- **Telemetry Overhead**: <5ms per request
- **Total Overhead**: <50ms with all features

## License

Part of HIGHGRAVITY suite - Research purposes only.

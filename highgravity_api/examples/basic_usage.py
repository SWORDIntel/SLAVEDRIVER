"""
Basic usage example for HIGHGRAVITY API.

This example demonstrates:
1. Auto-discovery of Antigravity language server
2. Sending LSP requests with automatic evasion
3. Getting routing proof
4. Checking rate limits
"""

from highgravity_api import HighGravityAPI


def main():
    print("="*60)
    print("HIGHGRAVITY API - Basic Usage Example")
    print("="*60)
    
    # Initialize with auto-discovery
    print("\n[1] Initializing API with auto-discovery...")
    api = HighGravityAPI(auto_discover=True)
    
    discovered = api.discover()
    if discovered['found']:
        print(f"  Found LS: PID={discovered['pid']}")
        print(f"  LSP Port: {discovered['lsp_port']}")
        print(f"  gRPC Port: {discovered['grpc_port']}")
        print(f"  CSRF: {discovered['csrf_token'][:20]}..." if discovered['csrf_token'] else "  CSRF: None")
        print(f"  API Key: {discovered['api_key'][:20]}..." if discovered['api_key'] else "  API Key: None")
    else:
        print("  ERROR: Could not discover language server")
        return
    
    # Connect
    print("\n[2] Connecting and initializing subsystems...")
    try:
        api.connect()
        print("  Connected successfully!")
    except Exception as e:
        print(f"  ERROR: {e}")
        return
    
    # Check status
    print("\n[3] Getting API status...")
    status = api.get_status()
    print(f"  Connected: {status['connected']}")
    if 'connections' in status:
        conn_stats = status['connections']
        print(f"  Connections: {conn_stats['healthy_connections']}/{conn_stats['total_connections']} healthy")
    if 'evasion' in status:
        evasion_stats = status['evasion']
        print(f"  Evasion tactics: {sum(1 for v in evasion_stats['tactics_enabled'].values() if v)} enabled")
    
    # Get routing proof
    print("\n[4] Getting routing proof for 'initialize' command...")
    try:
        proof = api.get_routing_proof('initialize', {
            'processId': 12345,
            'clientInfo': {'name': 'highgravity_example'},
            'rootUri': None,
            'capabilities': {}
        })
        
        print(f"  Proof ID: {proof.proof_id}")
        print(f"  Total latency: {proof.total_latency_ms:.1f}ms")
        print(f"  Hops: {len(proof.hops)}")
        for i, hop in enumerate(proof.hops, 1):
            print(f"    Hop {i}: {hop.hop_type} ({hop.latency_ms:.1f}ms)")
        print(f"  Routing chain: {' -> '.join(proof.routing_chain)}")
    except Exception as e:
        print(f"  ERROR: {e}")
    
    # Check limits
    print("\n[5] Checking rate limits...")
    try:
        if api.limit_monitor:
            limit_status = api.limit_monitor.check()
            print(f"  Tier: {limit_status.tier}")
            print(f"  Used: {limit_status.used:,} / {limit_status.total:,}")
            print(f"  Remaining: {limit_status.remaining:,}")
            print(f"  Percent used: {limit_status.percent_used:.1f}%")
            
            # Get prediction
            prediction = api.limit_monitor.predict_exhaustion_time()
            if prediction:
                print(f"\n  Prediction:")
                print(f"    Usage rate: {prediction['avg_rate_per_minute']:.1f} req/min")
                print(f"    Exhaustion in: {prediction['minutes_until_exhaustion']:.1f} minutes")
        else:
            print("  Limit monitoring disabled")
    except Exception as e:
        print(f"  ERROR: {e}")
    
    # Get telemetry stats
    print("\n[6] Getting telemetry stats...")
    try:
        if api.telemetry:
            stats = api.telemetry.get_stats()
            print(f"  Total requests: {stats['requests']}")
            print(f"  Responses: {stats['responses']}")
            print(f"  Errors: {stats['errors']} ({stats['error_rate']*100:.1f}%)")
            print(f"  Avg latency: {stats['avg_latency_ms']:.1f}ms")
            print(f"  Rate: {stats['requests_per_minute']:.1f} req/min")
        else:
            print("  Telemetry disabled")
    except Exception as e:
        print(f"  ERROR: {e}")
    
    # Cleanup
    print("\n[7] Disconnecting...")
    api.disconnect()
    print("  Disconnected successfully!")
    
    print("\n" + "="*60)
    print("Example complete!")
    print("="*60)


if __name__ == '__main__':
    main()

"""
Real command execution example with routing proof.

This example demonstrates:
1. Executing real commands through Antigravity
2. Capturing full routing proof
3. Verifying commands are actually routed
4. Analyzing latency breakdown
"""

import time
from highgravity_api import HighGravityAPI


def execute_and_prove(api, method, params, description):
    """Execute a command and generate routing proof."""
    print(f"\n--- {description} ---")
    
    # Get routing proof
    proof = api.get_routing_proof(method, params)
    
    print(f"Command: {method}")
    print(f"Proof ID: {proof.proof_id}")
    print(f"Timestamp: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(proof.start_time))}")
    
    print(f"\nRouting chain ({len(proof.hops)} hops):")
    for i, hop in enumerate(proof.hops, 1):
        print(f"  {i}. {hop.hop_type}")
        print(f"     Latency: {hop.latency_ms:.1f}ms")
        if hop.details:
            print(f"     Details: {hop.details}")
    
    print(f"\nChain: {' -> '.join(proof.routing_chain)}")
    
    print(f"\nLatency breakdown:")
    for hop_type, latency in proof.latency_breakdown.items():
        print(f"  {hop_type}: {latency:.1f}ms")
    print(f"  Total: {proof.total_latency_ms:.1f}ms")
    
    print(f"\nProof signature: {proof.proof_signature}")
    
    return proof


def demo_initialize(api):
    """Demonstrate LSP initialize command."""
    params = {
        'processId': 12345,
        'clientInfo': {'name': 'highgravity_api'},
        'rootUri': None,
        'capabilities': {}
    }
    
    return execute_and_prove(
        api, 'initialize', params,
        'LSP Initialize Command'
    )


def demo_get_status(api):
    """Demonstrate GetUserStatus gRPC call."""
    # gRPC calls don't need LSP params, they use HTTP/2 framing
    print("\n--- gRPC GetUserStatus ---")
    
    proof = api.router.get_routing_proof(
        method='GetUserStatus',
        params={},
        service='LanguageServerService'
    )
    
    print(f"Service: LanguageServerService")
    print(f"Method: GetUserStatus")
    print(f"Proof ID: {proof.proof_id}")
    print(f"\nRouting chain:")
    for hop in proof.hops:
        print(f"  - {hop.hop_type}: {hop.latency_ms:.1f}ms")
    
    return proof


def demo_multiple_commands(api):
    """Execute multiple commands and compare routing."""
    print("\n--- Multiple Commands Comparison ---")
    
    commands = [
        ('initialize', {'processId': 1, 'clientInfo': {'name': 'test'}, 'rootUri': None, 'capabilities': {}}, 'Initialize'),
        ('textDocument/didOpen', {'textDocument': {'uri': 'file:///test.py', 'languageId': 'python', 'version': 1, 'text': '# test'}}, 'DidOpen'),
        ('$/alive', {}, 'Heartbeat'),
    ]
    
    proofs = []
    for method, params, desc in commands:
        try:
            proof = api.get_routing_proof(method, params)
            proofs.append((desc, proof))
            print(f"\n{desc}:")
            print(f"  Total latency: {proof.total_latency_ms:.1f}ms")
            print(f"  Hops: {len(proof.hops)}")
        except Exception as e:
            print(f"\n{desc}: ERROR - {e}")
    
    # Compare
    if proofs:
        print("\n--- Comparison ---")
        avg_latency = sum(p.total_latency_ms for _, p in proofs) / len(proofs)
        print(f"Average latency across {len(proofs)} commands: {avg_latency:.1f}ms")
        
        fastest = min(proofs, key=lambda x: x[1].total_latency_ms)
        slowest = max(proofs, key=lambda x: x[1].total_latency_ms)
        
        print(f"Fastest: {fastest[0]} ({fastest[1].total_latency_ms:.1f}ms)")
        print(f"Slowest: {slowest[0]} ({slowest[1].total_latency_ms:.1f}ms)")


def demo_routing_trace(api):
    """Demonstrate full routing trace with recommendations."""
    print("\n--- Full Routing Trace ---")
    
    trace = api.router.trace_command(
        method='textDocument/completion',
        params={
            'textDocument': {'uri': 'file:///test.py'},
            'position': {'line': 0, 'character': 0}
        }
    )
    
    print("Trace Summary:")
    print(f"  Total hops: {trace['trace_summary']['total_hops']}")
    print(f"  Total latency: {trace['trace_summary']['total_latency_ms']:.1f}ms")
    print(f"  Routing chain: {trace['trace_summary']['routing_chain']}")
    
    if trace['trace_summary']['bottleneck']:
        print(f"  Bottleneck: {trace['trace_summary']['bottleneck']}")
    
    print("\nRecommendations:")
    for rec in trace['recommendations']:
        print(f"  - {rec}")


def demo_export_proofs(api):
    """Demonstrate exporting routing proofs."""
    print("\n--- Export Routing Proofs ---")
    
    # Generate a proof
    proof = api.get_routing_proof('initialize', {
        'processId': 1,
        'clientInfo': {'name': 'export_test'},
        'rootUri': None,
        'capabilities': {}
    })
    
    # Export as JSON
    import tempfile
    import os
    import json
    
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
        f.write(proof.to_json())
        json_path = f.name
    
    print(f"Exported to: {json_path}")
    
    # Show contents
    with open(json_path) as f:
        data = json.load(f)
    
    print(f"\nExported data:")
    print(f"  Command: {data['command']}")
    print(f"  Proof ID: {data['proof_id']}")
    print(f"  Total latency: {data['total_latency_ms']:.1f}ms")
    print(f"  Hops: {len(data['hops'])}")
    
    # Cleanup
    os.unlink(json_path)
    print("\n  Temp file cleaned up")


def demo_latency_history(api):
    """Demonstrate aggregated latency statistics."""
    print("\n--- Latency History ---")
    
    # Generate multiple proofs for statistics
    print("Generating 5 routing proofs for statistics...")
    
    for i in range(5):
        try:
            api.get_routing_proof('$/alive', {})
            print(f"  Proof {i+1}/5 generated")
            time.sleep(0.5)  # Small delay between requests
        except Exception as e:
            print(f"  Proof {i+1}/5 failed: {e}")
    
    # Get latency breakdown
    breakdown = api.router.get_latency_breakdown(hours=1)
    
    if breakdown:
        print(f"\nLatency statistics (last hour):")
        print(f"  Proofs collected: {breakdown.get('proof_count', 0)}")
        
        if 'total_latency' in breakdown:
            total = breakdown['total_latency']
            print(f"  Total latency:")
            print(f"    Average: {total.get('avg', 0):.1f}ms")
            print(f"    Min: {total.get('min', 0):.1f}ms")
            print(f"    Max: {total.get('max', 0):.1f}ms")
        
        if 'hop_breakdown' in breakdown:
            print(f"\n  Per-hop breakdown:")
            for hop_type, stats in breakdown['hop_breakdown'].items():
                print(f"    {hop_type}:")
                print(f"      Avg: {stats.get('avg', 0):.1f}ms")
                print(f"      Min: {stats.get('min', 0):.1f}ms")
                print(f"      Max: {stats.get('max', 0):.1f}ms")
    else:
        print("  No latency data collected yet")


def main():
    print("="*60)
    print("HIGHGRAVITY API - Real Command Execution Demo")
    print("="*60)
    
    # Initialize API
    print("\n[1] Initializing API...")
    api = HighGravityAPI(
        auto_discover=True,
        evasion_config={'jitter_enabled': False},  # Disable for demo speed
        telemetry=True,
    )
    
    try:
        api.connect()
        print("  Connected successfully!")
    except Exception as e:
        print(f"  ERROR: Could not connect: {e}")
        print("  Make sure Antigravity is running!")
        return
    
    # Run demos
    print("\n" + "="*60)
    print("Running Command Execution Demonstrations")
    print("="*60)
    
    try:
        demo_initialize(api)
    except Exception as e:
        print(f"  ERROR: {e}")
    
    try:
        demo_get_status(api)
    except Exception as e:
        print(f"  ERROR: {e}")
    
    try:
        demo_multiple_commands(api)
    except Exception as e:
        print(f"  ERROR: {e}")
    
    try:
        demo_routing_trace(api)
    except Exception as e:
        print(f"  ERROR: {e}")
    
    try:
        demo_export_proofs(api)
    except Exception as e:
        print(f"  ERROR: {e}")
    
    try:
        demo_latency_history(api)
    except Exception as e:
        print(f"  ERROR: {e}")
    
    # Cleanup
    print("\n[Cleanup] Disconnecting...")
    try:
        api.disconnect()
        print("  Disconnected successfully!")
    except Exception as e:
        print(f"  ERROR: {e}")
    
    print("\n" + "="*60)
    print("Demo complete!")
    print("="*60)


if __name__ == '__main__':
    main()

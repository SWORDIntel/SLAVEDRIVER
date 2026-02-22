"""
Evasion tactics demonstration for HIGHGRAVITY API.

This example demonstrates all evasion tactics:
1. Adaptive jitter
2. Connection pool load balancing
3. Traffic shaping with bursts
4. Request camouflage
5. Session rotation
6. Throttle adaptation
"""

import time
import random
from highgravity_api import HighGravityAPI


def demo_jitter(api):
    """Demonstrate jitter strategies."""
    print("\n--- Adaptive Jitter Demo ---")
    
    jitter = api.evasion.jitter
    
    print("Generating 10 delays with adaptive jitter:")
    delays = []
    for i in range(10):
        delay = jitter.get_delay()
        delays.append(delay)
        print(f"  Request {i+1}: {delay:.1f}ms delay")
        
        # Simulate response times to adapt
        simulated_response = random.gauss(100, 30)
        jitter.add_response_time(simulated_response)
    
    print(f"\n  Average delay: {sum(delays)/len(delays):.1f}ms")
    print(f"  Min delay: {min(delays):.1f}ms")
    print(f"  Max delay: {max(delays):.1f}ms")


def demo_connection_pool(api):
    """Demonstrate connection pool."""
    print("\n--- Connection Pool Demo ---")
    
    pool = api.connection_pool
    
    print("Pool statistics:")
    stats = pool.get_stats()
    print(f"  Total connections: {stats['total_connections']}")
    print(f"  Healthy: {stats['healthy_connections']}")
    print(f"  Unhealthy: {stats['unhealthy_connections']}")
    print(f"  Avg response time: {stats['avg_response_time']:.1f}ms")
    
    print("\nGetting connections with different strategies:")
    for strategy in ['round_robin', 'least_loaded']:
        conn = pool.get_connection(strategy=strategy)
        print(f"  {strategy}: {conn}")


def demo_traffic_shaper(api):
    """Demonstrate traffic shaping."""
    print("\n--- Traffic Shaper Demo ---")
    
    shaper = api.evasion.traffic_shaper
    
    print("Simulating 20 requests with burst pattern:")
    burst_count = 0
    total_wait = 0
    
    for i in range(20):
        if shaper.can_send():
            print(f"  Request {i+1}: SENT immediately")
            burst_count += 1
        else:
            wait = shaper.get_wait_time()
            total_wait += wait
            print(f"  Request {i+1}: WAIT {wait*1000:.1f}ms (rate limited)")
    
    print(f"\n  Burst requests: {burst_count}/20")
    print(f"  Total wait time: {total_wait*1000:.1f}ms")


def demo_camouflage(api):
    """Demonstrate request camouflage."""
    print("\n--- Request Camouflage Demo ---")
    
    camo = api.evasion.camouflage
    
    print("Generating 10 requests (30% should be legitimate):")
    legitimate_count = 0
    exploit_count = 0
    
    for i in range(10):
        if camo.should_send_legitimate():
            method, params = camo.get_legitimate_request()
            print(f"  Request {i+1}: LEGITIMATE - {method}")
            legitimate_count += 1
        else:
            method = 'textDocument/completion'
            params = {'position': {'line': 0, 'character': 0}}
            params = camo.randomize_payload(method, params)
            print(f"  Request {i+1}: EXPLOIT - {method} (with randomization)")
            exploit_count += 1
    
    print(f"\n  Legitimate: {legitimate_count}")
    print(f"  Exploit: {exploit_count}")


def demo_session_rotation(api):
    """Demonstrate session rotation."""
    print("\n--- Session Rotation Demo ---")
    
    rotator = api.evasion.session_rotator
    
    print("Current workspace and rotation:")
    print(f"  Initial workspace: {rotator.get_workspace()}")
    print(f"  Fingerprint: {rotator.get_session_fingerprint()}")
    
    print("\nSimulating 5 workspace changes:")
    for i in range(5):
        new_workspace = rotator.rotate_now()
        new_fingerprint = rotator.get_session_fingerprint()
        print(f"  Rotation {i+1}: workspace={new_workspace}, fingerprint={new_fingerprint}")


def demo_throttle_adaptation(api):
    """Demonstrate throttle adaptation."""
    print("\n--- Throttle Adaptation Demo ---")
    
    controller = api.evasion.throttle_controller
    
    print("Initial rate:", controller.get_current_rate())
    
    print("\nSimulating throttle responses:")
    for i in range(5):
        controller.report_throttle()
        print(f"  Throttle {i+1}: rate = {controller.get_current_rate()} req/s")
    
    print("\nSimulating successful responses (recovery):")
    for i in range(10):
        controller.report_success()
        print(f"  Success {i+1}: rate = {controller.get_current_rate()} req/s")


def demo_combined_evasion(api):
    """Demonstrate combined evasion on actual requests."""
    print("\n--- Combined Evasion Demo ---")
    
    print("Sending 5 requests with full evasion:")
    
    for i in range(5):
        # Prepare request with evasion
        method, params, context = api.evasion.prepare_request(
            'textDocument/completion',
            {'textDocument': {'uri': f'file:///test{i}.py'}, 'position': {'line': 0, 'character': 0}}
        )
        
        print(f"\n  Request {i+1}:")
        print(f"    Method: {method}")
        print(f"    Workspace: {context.workspace_id}")
        print(f"    Session: {context.session_fingerprint}")
        print(f"    Evasion applied: {api.evasion.get_status()['tactics_enabled']}")
        
        # Simulate response
        simulated_latency = random.gauss(150, 50)
        api.evasion.report_response(context, simulated_latency, throttled=(i == 3))
        
        print(f"    Response latency: {simulated_latency:.1f}ms")
        if i == 3:
            print(f"    (Simulated throttle detected - rate adjusted)")


def main():
    print("="*60)
    print("HIGHGRAVITY API - Evasion Tactics Demo")
    print("="*60)
    
    # Initialize API
    print("\n[1] Initializing API...")
    api = HighGravityAPI(
        auto_discover=True,
        evasion_config={
            'jitter_type': 'adaptive',
            'jitter_base_ms': 100,
            'load_balance_enabled': True,
            'connection_pool_min': 5,
            'connection_pool_max': 10,
            'traffic_shaping_enabled': True,
            'burst_size': 5,
            'burst_interval': 1.0,
            'camouflage_enabled': True,
            'legitimate_ratio': 0.3,
            'session_rotation_enabled': True,
            'workspace_count': 5,
            'rotation_interval_seconds': 60,
        }
    )
    
    try:
        api.connect()
        print("  Connected successfully!")
    except Exception as e:
        print(f"  WARNING: Could not connect - running demos without actual connections")
        print(f"  Error: {e}")
    
    # Run demos
    print("\n" + "="*60)
    print("Running Evasion Tactic Demonstrations")
    print("="*60)
    
    try:
        demo_jitter(api)
    except Exception as e:
        print(f"  ERROR: {e}")
    
    try:
        demo_connection_pool(api)
    except Exception as e:
        print(f"  ERROR: {e}")
    
    try:
        demo_traffic_shaper(api)
    except Exception as e:
        print(f"  ERROR: {e}")
    
    try:
        demo_camouflage(api)
    except Exception as e:
        print(f"  ERROR: {e}")
    
    try:
        demo_session_rotation(api)
    except Exception as e:
        print(f"  ERROR: {e}")
    
    try:
        demo_throttle_adaptation(api)
    except Exception as e:
        print(f"  ERROR: {e}")
    
    try:
        demo_combined_evasion(api)
    except Exception as e:
        print(f"  ERROR: {e}")
    
    # Show final status
    print("\n" + "="*60)
    print("Final Evasion Status")
    print("="*60)
    try:
        status = api.evasion.get_status()
        print(f"  Current rate: {status['current_rate']} req/s")
        print(f"  Current workspace: {status['current_workspace']}")
        print(f"  Connection pool: {status['healthy_connections']}/{status['connection_pool_size']} healthy")
        print(f"  Tactics enabled:")
        for tactic, enabled in status['tactics_enabled'].items():
            print(f"    {tactic}: {'enabled' if enabled else 'disabled'}")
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

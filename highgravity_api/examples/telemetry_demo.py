"""
Telemetry demonstration for HIGHGRAVITY API.

This example demonstrates telemetry capture capabilities:
1. Real-time event capture
2. Statistics aggregation
3. Time-series data
4. Event streaming
5. Data export
"""

import time
import threading
from highgravity_api import HighGravityAPI
from highgravity_api.telemetry import EventType


def demo_basic_telemetry(api):
    """Demonstrate basic telemetry capture."""
    print("\n--- Basic Telemetry Capture ---")
    
    telemetry = api.telemetry
    
    # Capture some events
    print("Capturing 5 mock events...")
    for i in range(5):
        telemetry.capture_request(
            method='textDocument/completion',
            params={'uri': f'file:///test{i}.py'},
            connection_id=f'conn_{i}',
            evasion_tactics=['jitter', 'camouflage']
        )
        
        time.sleep(0.1)  # Small delay
        
        telemetry.capture_response(
            method='textDocument/completion',
            response={'items': []},
            latency_ms=150 + (i * 10),
            connection_id=f'conn_{i}'
        )
    
    print("  5 events captured")
    
    # Get stats
    stats = telemetry.get_stats()
    print(f"\n  Telemetry stats:")
    print(f"    Requests: {stats['requests']}")
    print(f"    Responses: {stats['responses']}")
    print(f"    Avg latency: {stats['avg_latency_ms']:.1f}ms")
    print(f"    Error rate: {stats['error_rate']*100:.1f}%")


def demo_event_filtering(api):
    """Demonstrate event filtering."""
    print("\n--- Event Filtering ---")
    
    telemetry = api.telemetry
    
    # Capture different event types
    telemetry.capture_throttle('textDocument/completion')
    telemetry.capture_error('textDocument/hover', 'timeout')
    
    # Get filtered events
    print("Events by type:")
    
    request_events = telemetry.get_events(event_type=EventType.REQUEST_SENT)
    print(f"  REQUEST_SENT: {len(request_events)} events")
    
    response_events = telemetry.get_events(event_type=EventType.RESPONSE_RECEIVED)
    print(f"  RESPONSE_RECEIVED: {len(response_events)} events")
    
    throttle_events = telemetry.get_events(event_type=EventType.THROTTLE_DETECTED)
    print(f"  THROTTLE_DETECTED: {len(throttle_events)} events")
    
    error_events = telemetry.get_events(event_type=EventType.ERROR)
    print(f"  ERROR: {len(error_events)} events")
    
    # Get by method
    completion_events = telemetry.get_events(method='textDocument/completion')
    print(f"\nEvents for 'textDocument/completion': {len(completion_events)}")


def demo_event_streaming(api):
    """Demonstrate real-time event streaming."""
    print("\n--- Real-time Event Streaming ---")
    
    telemetry = api.telemetry
    
    print("Streaming events for 3 seconds...")
    
    # Start a background thread to generate events
    stop_flag = threading.Event()
    
    def generate_events():
        count = 0
        while not stop_flag.is_set() and count < 10:
            telemetry.capture_request(
                method='textDocument/didChange',
                params={'version': count},
            )
            count += 1
            time.sleep(0.3)
    
    generator = threading.Thread(target=generate_events)
    generator.start()
    
    # Stream events
    received = 0
    try:
        for event in telemetry.stream_events():
            print(f"  [{event.event_type.value}] {event.method} at {event.timestamp:.3f}")
            received += 1
            if received >= 5:  # Stop after 5 events
                break
    except Exception as e:
        print(f"  Streaming error: {e}")
    
    stop_flag.set()
    generator.join()
    
    print(f"  Streamed {received} events")


def demo_method_breakdown(api):
    """Demonstrate method-specific statistics."""
    print("\n--- Method Breakdown ---")
    
    telemetry = api.telemetry
    
    # Generate events for different methods
    methods = [
        ('textDocument/completion', 200),
        ('textDocument/hover', 100),
        ('textDocument/definition', 150),
        ('workspace/symbol', 300),
    ]
    
    print("Generating events for different methods...")
    for method, base_latency in methods:
        for i in range(3):
            telemetry.capture_request(method=method, params={})
            telemetry.capture_response(
                method=method,
                response={},
                latency_ms=base_latency + (i * 20)
            )
    
    # Get stats
    stats = telemetry.get_stats()
    print("\nMethod breakdown:")
    for method, data in stats['method_breakdown'].items():
        print(f"  {method}:")
        print(f"    Count: {data['count']}")
        print(f"    Avg latency: {data['avg_latency_ms']:.1f}ms")
        print(f"    Error rate: {data['error_rate']*100:.1f}%")


def demo_export(api):
    """Demonstrate data export."""
    print("\n--- Data Export ---")
    
    telemetry = api.telemetry
    
    import tempfile
    import os
    
    # Export to JSON
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
        json_path = f.name
    
    print(f"Exporting to JSON: {json_path}")
    telemetry.export_json(json_path, hours=1)
    
    # Check file
    if os.path.exists(json_path):
        size = os.path.getsize(json_path)
        print(f"  Exported {size} bytes")
        
        # Show preview
        with open(json_path) as f:
            content = f.read()[:200]
        print(f"  Preview: {content}...")
    
    # Export to CSV
    with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
        csv_path = f.name
    
    print(f"\nExporting to CSV: {csv_path}")
    telemetry.export_csv(csv_path, hours=1)
    
    if os.path.exists(csv_path):
        size = os.path.getsize(csv_path)
        print(f"  Exported {size} bytes")
        
        # Show preview
        with open(csv_path) as f:
            lines = f.readlines()[:5]
        print("  Preview:")
        for line in lines:
            print(f"    {line.strip()}")
    
    # Cleanup
    os.unlink(json_path)
    os.unlink(csv_path)
    print("\n  Temp files cleaned up")


def demo_summary(api):
    """Demonstrate telemetry summary."""
    print("\n--- Telemetry Summary ---")
    
    summary = api.telemetry.get_summary()
    print(summary)


def demo_time_series(api):
    """Demonstrate time-series data."""
    print("\n--- Time Series Data ---")
    
    # Generate some time-series data points
    telemetry = api.telemetry
    
    print("Time-series data points (last 24 hours):")
    time_series = telemetry.get_time_series(hours=24)
    
    if time_series:
        print(f"  {len(time_series)} data points")
        for i, point in enumerate(time_series[:5]):  # Show first 5
            print(f"  Point {i+1}:")
            print(f"    Timestamp: {point['timestamp']:.0f}")
            print(f"    Requests/min: {point.get('requests_per_minute', 0):.1f}")
            print(f"    Avg latency: {point.get('avg_latency_ms', 0):.1f}ms")
    else:
        print("  No time-series data yet (requires 1+ minute of activity)")


def main():
    print("="*60)
    print("HIGHGRAVITY API - Telemetry Demo")
    print("="*60)
    
    # Initialize API with telemetry enabled
    print("\n[1] Initializing API with telemetry...")
    api = HighGravityAPI(
        auto_discover=True,
        telemetry=True,
        evasion_config={'jitter_enabled': False}  # Disable jitter for speed
    )
    
    try:
        api.connect()
        print("  Connected successfully!")
    except Exception as e:
        print(f"  WARNING: Could not connect - running demos without actual connections")
        print(f"  Error: {e}")
    
    # Run demos
    print("\n" + "="*60)
    print("Running Telemetry Demonstrations")
    print("="*60)
    
    try:
        demo_basic_telemetry(api)
    except Exception as e:
        print(f"  ERROR: {e}")
    
    try:
        demo_event_filtering(api)
    except Exception as e:
        print(f"  ERROR: {e}")
    
    try:
        demo_event_streaming(api)
    except Exception as e:
        print(f"  ERROR: {e}")
    
    try:
        demo_method_breakdown(api)
    except Exception as e:
        print(f"  ERROR: {e}")
    
    try:
        demo_export(api)
    except Exception as e:
        print(f"  ERROR: {e}")
    
    try:
        demo_summary(api)
    except Exception as e:
        print(f"  ERROR: {e}")
    
    try:
        demo_time_series(api)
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

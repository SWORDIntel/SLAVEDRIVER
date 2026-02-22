"""
Direct backend communication example.

This example demonstrates:
1. Direct gRPC calls to CloudCode API
2. OAuth authentication
3. Multiple endpoint testing
4. Response parsing
"""

from highgravity_api.standalone_api import StandaloneHighGravityAPI
from highgravity_api.direct_backend import DirectBackendClient, CLOUDCODE_ENDPOINTS
import json
import time


def test_direct_backend():
    """Test direct backend client."""
    print("="*60)
    print("DIRECT BACKEND CLIENT TEST")
    print("="*60)
    
    # Initialize API to get OAuth token
    api = StandaloneHighGravityAPI(auto_acquire_token=True)
    
    try:
        api.connect()
        print(f"Connected to: {api.config.get_backend_endpoint()}")
        
        # Get token
        token = api._current_token
        if not token:
            print("No OAuth token available!")
            return
        
        print(f"OAuth token: {token[:30]}...")
        
        # Test various endpoints
        backend_client = api._backend_client
        
        print("\n--- Testing CloudCode Endpoints ---")
        
        # Test GetUserStatus
        print("\n1. GetUserStatus:")
        response = backend_client.get_user_status(oauth_token=token)
        print(f"   Status: {response.status} ({response.status_text})")
        if response.message:
            print(f"   Message: {response.message}")
        if response.data:
            try:
                data = json.loads(response.data.decode())
                print(f"   Data keys: {list(data.keys())}")
            except Exception:
                print(f"   Data length: {len(response.data)} bytes")
        
        # Test ListModelConfigs
        print("\n2. ListModelConfigs:")
        response = backend_client.list_model_configs(oauth_token=token)
        print(f"   Status: {response.status} ({response.status_text})")
        if response.data:
            try:
                data = json.loads(response.data.decode())
                if 'modelConfigs' in data:
                    configs = data['modelConfigs']
                    print(f"   Models: {len(configs)}")
                    for config in configs[:3]:  # Show first 3
                        name = config.get('displayName', config.get('name', 'Unknown'))
                        print(f"     - {name}")
            except Exception:
                print(f"   Raw data: {response.data[:100]}...")
        
        # Test ListAgents
        print("\n3. ListAgents:")
        response = backend_client.list_agents(oauth_token=token)
        print(f"   Status: {response.status} ({response.status_text})")
        if response.data:
            try:
                data = json.loads(response.data.decode())
                if 'agents' in data:
                    agents = data['agents']
                    print(f"   Agents: {len(agents)}")
                    for agent in agents[:3]:  # Show first 3
                        name = agent.get('displayName', agent.get('name', 'Unknown'))
                        print(f"     - {name}")
            except Exception:
                pass
        
        # Test GetCodeAssistGlobalUserSetting
        print("\n4. GetCodeAssistGlobalUserSetting:")
        response = backend_client.get_code_assist_settings(oauth_token=token)
        print(f"   Status: {response.status} ({response.status_text})")
        if response.data:
            try:
                data = json.loads(response.data.decode())
                print(f"   Settings keys: {list(data.keys())}")
            except Exception:
                pass
        
        # Test with invalid token
        print("\n5. Invalid Token Test:")
        response = backend_client.get_user_status(oauth_token="invalid_token")
        print(f"   Status: {response.status} ({response.status_text})")
        print(f"   Expected: 16 (UNAUTHENTICATED)")
        
    except Exception as e:
        print(f"Error: {e}")
    
    finally:
        api.disconnect()


def test_all_endpoints():
    """Test all available CloudCode endpoints."""
    print("\n" + "="*60)
    print("ALL ENDPOINTS TEST")
    print("="*60)
    
    api = StandaloneHighGravityAPI(auto_acquire_token=True)
    
    try:
        api.connect()
        token = api._current_token
        backend_client = api._backend_client
        
        print(f"Testing {len(CLOUDCODE_ENDPOINTS)} endpoints...")
        
        results = {}
        
        for endpoint_name, endpoint_path in CLOUDCODE_ENDPOINTS.items():
            print(f"\n{endpoint_name}:")
            
            try:
                # Extract service and method from path
                parts = endpoint_path.split('/')
                if len(parts) >= 4:
                    service = parts[1]
                    method = parts[2]
                    
                    response = backend_client.call_cloudcode(method, b"", token)
                    
                    results[endpoint_name] = {
                        'status': response.status,
                        'status_text': response.status_text,
                        'success': response.is_success,
                        'has_data': bool(response.data),
                    }
                    
                    print(f"   Status: {response.status} ({response.status_text})")
                    if response.is_success:
                        print(f"   ✓ Success")
                    else:
                        print(f"   ✗ Failed")
                        if response.message:
                            print(f"   Message: {response.message}")
                else:
                    print(f"   Invalid endpoint format")
                    
            except Exception as e:
                results[endpoint_name] = {
                    'status': 'ERROR',
                    'status_text': str(e),
                    'success': False,
                    'has_data': False,
                }
                print(f"   Error: {e}")
        
        # Summary
        print("\n--- SUMMARY ---")
        successful = sum(1 for r in results.values() if r['success'])
        total = len(results)
        print(f"Successful: {successful}/{total}")
        
        print("\nSuccessful endpoints:")
        for name, result in results.items():
            if result['success']:
                print(f"  ✓ {name}")
        
        print("\nFailed endpoints:")
        for name, result in results.items():
            if not result['success']:
                print(f"  ✗ {name} - {result['status_text']}")
        
    except Exception as e:
        print(f"Error: {e}")
    
    finally:
        api.disconnect()


def test_connection_methods():
    """Test different connection methods."""
    print("\n" + "="*60)
    print("CONNECTION METHODS TEST")
    print("="*60)
    
    # Test 1: With TLS (default)
    print("\n1. With TLS (default):")
    client1 = DirectBackendClient(use_tls=True)
    if client1.connect():
        print("   ✓ Connected with TLS")
        client1.disconnect()
    else:
        print("   ✗ Failed to connect with TLS")
    
    # Test 2: Without TLS
    print("\n2. Without TLS:")
    client2 = DirectBackendClient(use_tls=False)
    if client2.connect():
        print("   ✓ Connected without TLS")
        client2.disconnect()
    else:
        print("   ✗ Failed to connect without TLS")
    
    # Test 3: Context manager
    print("\n3. Context Manager:")
    try:
        with DirectBackendClient() as client:
            if client.is_connected():
                print("   ✓ Connected via context manager")
            else:
                print("   ✗ Failed to connect via context manager")
    except Exception as e:
        print(f"   Error: {e}")
    
    # Test 4: Connection test method
    print("\n4. Connection Test Method:")
    with DirectBackendClient() as client:
        test_result = client.test_connection()
        print(f"   Test result: {test_result}")


def test_error_handling():
    """Test error handling scenarios."""
    print("\n" + "="*60)
    print("ERROR HANDLING TEST")
    print("="*60)
    
    client = DirectBackendClient()
    
    # Test 1: Invalid host
    print("\n1. Invalid Host:")
    client.host = "invalid.example.com"
    if client.connect():
        print("   Unexpectedly connected")
        client.disconnect()
    else:
        print("   ✓ Failed to connect (expected)")
    
    # Test 2: Invalid port
    print("\n2. Invalid Port:")
    client.host = "daily-cloudcode-pa.googleapis.com"
    client.port = 99999
    if client.connect():
        print("   Unexpectedly connected")
        client.disconnect()
    else:
        print("   ✓ Failed to connect (expected)")
    
    # Test 3: Call without connection
    print("\n3. Call Without Connection:")
    client.disconnect()  # Ensure disconnected
    response = client.call("test", "test")
    print(f"   Response: {response.status} - {response.message}")
    
    # Test 4: Invalid service
    print("\n4. Invalid Service:")
    client.host = "daily-cloudcode-pa.googleapis.com"
    client.port = 443
    if client.connect():
        response = client.call("InvalidService", "InvalidMethod")
        print(f"   Response: {response.status} - {response.message}")
        client.disconnect()


def performance_test():
    """Simple performance test."""
    print("\n" + "="*60)
    print("PERFORMANCE TEST")
    print("="*60)
    
    api = StandaloneHighGravityAPI(auto_acquire_token=True)
    
    try:
        api.connect()
        token = api._current_token
        backend_client = api._backend_client
        
        # Test multiple requests
        num_requests = 10
        print(f"\nSending {num_requests} requests...")
        
        times = []
        for i in range(num_requests):
            start = time.time()
            response = backend_client.get_user_status(oauth_token=token)
            end = time.time()
            
            times.append(end - start)
            print(f"  Request {i+1}: {response.status} ({(end-start)*1000:.1f}ms)")
        
        # Statistics
        avg_time = sum(times) / len(times)
        min_time = min(times)
        max_time = max(times)
        
        print(f"\nStatistics:")
        print(f"  Average: {avg_time*1000:.1f}ms")
        print(f"  Min: {min_time*1000:.1f}ms")
        print(f"  Max: {max_time*1000:.1f}ms")
        print(f"  Total: {sum(times)*1000:.1f}ms")
        
    except Exception as e:
        print(f"Error: {e}")
    
    finally:
        api.disconnect()


if __name__ == '__main__':
    test_direct_backend()
    test_all_endpoints()
    test_connection_methods()
    test_error_handling()
    performance_test()
    
    print("\n" + "="*60)
    print("Direct backend examples complete!")
    print("="*60)

"""
Basic usage example for Standalone HIGHGRAVITY API.

This example demonstrates:
1. Standalone API initialization without Antigravity
2. Automated OAuth token acquisition
3. LSP requests via local server
4. Direct backend calls
5. Routing proof generation
"""

from highgravity_api.standalone_api import StandaloneHighGravityAPI
from highgravity_api.standalone_config import StandaloneConfig


def main():
    print("="*60)
    print("STANDALONE HIGHGRAVITY API - Basic Usage Example")
    print("="*60)
    
    # Initialize with auto token acquisition
    print("\n[1] Initializing Standalone API...")
    api = StandaloneHighGravityAPI(
        backend_host="daily-cloudcode-pa.googleapis.com",
        auto_acquire_token=True,
    )
    
    # Alternative: Use existing token
    # api = StandaloneHighGravityAPI(
    #     oauth_token="ya29.a0ATkoCc5RlK6Xe...",
    #     auto_acquire_token=False,
    # )
    
    try:
        # Connect and acquire token
        print("\n[2] Connecting and acquiring OAuth token...")
        api.connect()
        print("  Connected successfully!")
        
        # Show status
        status = api.get_status()
        print(f"\n[3] API Status:")
        print(f"  Connected: {status['connected']}")
        print(f"  Backend: {status['backend_endpoint']}")
        print(f"  LSP endpoint: {status['lsp_endpoint']}")
        print(f"  Has token: {status['has_token']}")
        
        if 'token_info' in status:
            token_info = status['token_info']
            print(f"  Token valid: {token_info['valid']}")
            if token_info['expires_at']:
                import datetime
                expires = datetime.datetime.fromtimestamp(token_info['expires_at'])
                print(f"  Token expires: {expires}")
        
        # Test LSP call
        print("\n[4] Testing LSP call...")
        try:
            response = api.lsp_call('initialize', {
                'processId': 12345,
                'clientInfo': {'name': 'standalone_example'},
                'rootUri': None,
                'capabilities': {}
            })
            
            if response and 'result' in response:
                print("  LSP initialize successful!")
                capabilities = response['result'].get('capabilities', {})
                print(f"  Server capabilities: {list(capabilities.keys())}")
            else:
                print("  LSP initialize failed or no response")
                
        except Exception as e:
            print(f"  LSP call error: {e}")
        
        # Test backend call
        print("\n[5] Testing direct backend call...")
        try:
            response = api.backend_call(
                service="google.internal.cloud.code.v1internal.CloudCode",
                method="GetUserStatus"
            )
            
            if response:
                print(f"  Backend call status: {response.status} ({response.status_text})")
                if response.message:
                    print(f"  Message: {response.message}")
            else:
                print("  Backend call failed")
                
        except Exception as e:
            print(f"  Backend call error: {e}")
        
        # Get routing proof
        print("\n[6] Getting routing proof...")
        try:
            proof = api.get_routing_proof('initialize', {
                'processId': 12345,
                'clientInfo': {'name': 'standalone_example'},
                'rootUri': None,
                'capabilities': {}
            })
            
            print(f"  Proof ID: {proof.proof_id}")
            print(f"  Total latency: {proof.total_latency_ms:.1f}ms")
            print(f"  Hops: {len(proof.hops)}")
            print(f"  Routing chain: {' -> '.join(proof.routing_chain)}")
            
            for i, hop in enumerate(proof.hops, 1):
                print(f"    Hop {i}: {hop.hop_type} ({hop.latency_ms:.1f}ms)")
                
        except Exception as e:
            print(f"  Routing proof error: {e}")
        
        # Show evasion status
        if api._evasion:
            print("\n[7] Evasion tactics:")
            evasion_status = api._evasion.get_status()
            enabled_tactics = [t for t, enabled in evasion_status['tactics_enabled'].items() if enabled]
            print(f"  Enabled: {', '.join(enabled_tactics) if enabled_tactics else 'None'}")
            print(f"  Current rate: {evasion_status.get('current_rate', 'N/A')} req/s")
        
        # Show telemetry
        if api._telemetry:
            print("\n[8] Telemetry stats:")
            stats = api._telemetry.get_stats()
            print(f"  Requests: {stats['requests']}")
            print(f"  Responses: {stats['responses']}")
            print(f"  Errors: {stats['errors']}")
            if stats['requests'] > 0:
                print(f"  Avg latency: {stats['avg_latency_ms']:.1f}ms")
        
        # Show limit monitoring
        if api._limit_monitor:
            print("\n[9] Limit monitoring:")
            limit_status = api._limit_monitor.check()
            print(f"  Tier: {limit_status.tier}")
            print(f"  Used: {limit_status.used:,} / {limit_status.total:,}")
            print(f"  Remaining: {limit_status.remaining:,}")
            print(f"  Percent used: {limit_status.percent_used:.1f}%")
            
            prediction = api._limit_monitor.predict_exhaustion_time()
            if prediction:
                print(f"  Prediction: {prediction['minutes_until_exhaustion']:.1f} min until exhaustion")
        
    except Exception as e:
        print(f"\nERROR: {e}")
        print("\nTroubleshooting:")
        print("1. Ensure you have internet connection")
        print("2. Check if OAuth flow completed in browser")
        print("3. Verify Google account has CloudCode access")
        return
    
    finally:
        # Cleanup
        print("\n[10] Disconnecting...")
        api.disconnect()
        print("  Disconnected successfully!")
    
    print("\n" + "="*60)
    print("Standalone example complete!")
    print("="*60)


def demo_with_config_file():
    """Example using configuration file."""
    print("\n" + "="*60)
    print("CONFIG FILE DEMO")
    print("="*60)
    
    # Create config
    config = StandaloneConfig(
        backend_host="daily-cloudcode-pa.googleapis.com",
        auto_acquire_token=True,
        enable_evasion=True,
        enable_telemetry=True,
        enable_limit_monitoring=True,
    )
    
    # Save config
    config_file = "standalone_config.json"
    config.save(config_file)
    print(f"Saved config to {config_file}")
    
    # Load and use config
    loaded_config = StandaloneConfig.load(config_file)
    
    with StandaloneHighGravityAPI(config=loaded_config) as api:
        print("Connected using loaded config!")
        status = api.get_status()
        print(f"Backend: {status['backend_endpoint']}")
        print(f"Has token: {status['has_token']}")
    
    # Cleanup
    import os
    os.unlink(config_file)
    print("Cleaned up config file")


def demo_manual_token():
    """Example with manually provided token."""
    print("\n" + "="*60)
    print("MANUAL TOKEN DEMO")
    print("="*60)
    
    # This would be your actual OAuth token
    # token = "ya29.a0ATkoCc5RlK6Xe..."
    token = None  # Replace with actual token for real usage
    
    if token:
        api = StandaloneHighGravityAPI(
            oauth_token=token,
            auto_acquire_token=False,
        )
        
        with api:
            print("Connected with manual token!")
            response = api.backend_call(
                service="google.internal.cloud.code.v1internal.CloudCode",
                method="GetUserStatus"
            )
            
            if response:
                print(f"Status: {response.status} ({response.status_text})")
    else:
        print("No token provided - skipping manual token demo")
        print("To test manual token:")
        print("1. Get OAuth token from Antigravity state DB")
        print("2. Replace token variable above")
        print("3. Run this demo again")


if __name__ == '__main__':
    main()
    
    # Additional demos
    demo_with_config_file()
    demo_manual_token()

"""
OAuth flow automation example.

This example demonstrates:
1. Automated OAuth token acquisition
2. Token storage and retrieval
3. Token refresh
4. Token revocation
5. Multiple user profiles
"""

from highgravity_api.standalone_api import StandaloneHighGravityAPI
from highgravity_api.oauth_token_manager import OAuthTokenManager, TokenInfo
from highgravity_api.standalone_config import OAuthConfig, StandaloneConfig
import json
import time
import os


def demo_oauth_flow():
    """Demonstrate complete OAuth flow."""
    print("="*60)
    print("OAUTH FLOW DEMONSTRATION")
    print("="*60)
    
    # Create OAuth config
    oauth_config = OAuthConfig(
        client_id="77185425430.apps.googleusercontent.com",
        scopes=[
            "openid",
            "email",
            "profile",
            "https://www.googleapis.com/auth/cloudcode"
        ],
        redirect_uri="http://localhost:8080/callback",
        token_file="oauth_tokens.json"
    )
    
    print("\n[1] OAuth Configuration:")
    print(f"  Client ID: {oauth_config.client_id}")
    print(f"  Scopes: {', '.join(oauth_config.scopes)}")
    print(f"  Redirect URI: {oauth_config.redirect_uri}")
    print(f"  Token file: {oauth_config.token_file}")
    
    # Initialize token manager
    print("\n[2] Initializing Token Manager...")
    token_manager = OAuthTokenManager(oauth_config)
    
    # Check for existing token
    print("\n[3] Checking for existing token...")
    if token_manager.is_token_valid():
        print("  ✓ Valid token found")
        token_info = token_manager.get_token_info()
        print(f"  Token expires: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(token_info.expires_at))}")
    else:
        print("  ✗ No valid token found")
    
    # Acquire new token
    print("\n[4] Acquiring new token...")
    print("  (Browser will open for OAuth authentication)")
    
    token = token_manager.get_token(force_refresh=True)
    
    if token:
        print(f"  ✓ Token acquired: {token[:30]}...")
        
        # Show token info
        token_info = token_manager.get_token_info()
        if token_info:
            print(f"\n[5] Token Information:")
            print(f"  Type: {token_info.token_type}")
            print(f"  Expires in: {token_info.expires_in} seconds")
            print(f"  Expires at: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(token_info.expires_at))}")
            print(f"  Has refresh token: {'Yes' if token_info.refresh_token else 'No'}")
            print(f"  Scope: {token_info.scope}")
    else:
        print("  ✗ Failed to acquire token")
        return
    
    # Test token with backend
    print("\n[6] Testing token with backend...")
    api = StandaloneHighGravityAPI(oauth_token=token, auto_acquire_token=False)
    
    try:
        api.connect()
        
        # Test backend call
        response = api.backend_call(
            service="google.internal.cloud.code.v1internal.CloudCode",
            method="GetUserStatus"
        )
        
        if response:
            print(f"  Backend response: {response.status} ({response.status_text})")
            if response.is_success:
                print("  ✓ Token works with backend!")
            else:
                print("  ✗ Token rejected by backend")
        else:
            print("  ✗ No backend response")
        
        api.disconnect()
        
    except Exception as e:
        print(f"  Error: {e}")
    
    # Demonstrate token refresh
    if token_info and token_info.refresh_token:
        print("\n[7] Testing token refresh...")
        
        # Force refresh
        new_token = token_manager.get_token(force_refresh=True)
        
        if new_token and new_token != token:
            print("  ✓ Token refreshed successfully")
            print(f"  New token: {new_token[:30]}...")
        else:
            print("  ✗ Token refresh failed or returned same token")
    
    # Show stored token file
    if os.path.exists(oauth_config.token_file):
        print(f"\n[8] Token file contents ({oauth_config.token_file}):")
        with open(oauth_config.token_file, 'r') as f:
            data = json.load(f)
        
        print(f"  Access token: {data['access_token'][:30]}...")
        print(f"  Token type: {data['token_type']}")
        print(f"  Expires in: {data['expires_in']}")
        print(f"  Obtained at: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(data['obtained_at']))}")
        if data.get('refresh_token'):
            print(f"  Refresh token: {data['refresh_token'][:30]}...")
    
    # Cleanup
    print("\n[9] Cleanup...")
    if token_manager.revoke_token():
        print("  ✓ Token revoked")
    else:
        print("  ✗ Failed to revoke token")
    
    if os.path.exists(oauth_config.token_file):
        os.unlink(oauth_config.token_file)
        print("  ✓ Token file deleted")


def demo_multiple_profiles():
    """Demonstrate multiple user profiles."""
    print("\n" + "="*60)
    print("MULTIPLE USER PROFILES DEMO")
    print("="*60)
    
    profiles = ["user1", "user2", "user3"]
    token_managers = {}
    
    for profile in profiles:
        print(f"\n--- Profile: {profile} ---")
        
        # Create profile-specific config
        oauth_config = OAuthConfig(
            token_file=f"{profile}_tokens.json",
            redirect_uri=f"http://localhost:808{profiles.index(profile)}/callback"
        )
        
        # Initialize token manager
        token_manager = OAuthTokenManager(oauth_config)
        token_managers[profile] = token_manager
        
        # Check existing token
        if token_manager.is_token_valid():
            print(f"  ✓ {profile}: Valid token exists")
            token_info = token_manager.get_token_info()
            print(f"    Expires: {time.strftime('%H:%M:%S', time.localtime(token_info.expires_at))}")
        else:
            print(f"  ✗ {profile}: No valid token")
            
            # Acquire token (commented out to avoid multiple OAuth flows)
            # print(f"  Acquiring token for {profile}...")
            # token = token_manager.get_token()
            # if token:
            #     print(f"    ✓ Token acquired")
            # else:
            #     print(f"    ✗ Failed to acquire token")
    
    # Show summary
    print("\n--- Profile Summary ---")
    for profile, manager in token_managers.items():
        valid = manager.is_token_valid()
        print(f"  {profile}: {'✓' if valid else '✗'}")
    
    # Cleanup
    print("\n--- Cleanup ---")
    for profile in profiles:
        token_file = f"{profile}_tokens.json"
        if os.path.exists(token_file):
            os.unlink(token_file)
            print(f"  ✓ Deleted {token_file}")


def demo_token_storage():
    """Demonstrate token storage mechanisms."""
    print("\n" + "="*60)
    print("TOKEN STORAGE DEMONSTRATION")
    print("="*60)
    
    # Test 1: File storage
    print("\n1. File Storage:")
    token_file = "test_tokens.json"
    oauth_config = OAuthConfig(token_file=token_file)
    
    # Create token manager and acquire token
    token_manager = OAuthTokenManager(oauth_config)
    
    print("  Acquiring token...")
    token = token_manager.get_token()
    
    if token and os.path.exists(token_file):
        print(f"  ✓ Token stored in {token_file}")
        
        # Check file permissions
        file_stat = os.stat(token_file)
        permissions = oct(file_stat.st_mode)[-3:]
        print(f"  File permissions: {permissions}")
        
        # Show file size
        size = os.path.getsize(token_file)
        print(f"  File size: {size} bytes")
    
    # Test 2: Memory storage (no file)
    print("\n2. Memory Storage (no file):")
    memory_config = OAuthConfig(token_file=None)
    memory_manager = OAuthTokenManager(memory_config)
    
    # Load existing token from file
    if os.path.exists(token_file):
        with open(token_file, 'r') as f:
            data = json.load(f)
        
        # Manually set token
        memory_manager._current_token = TokenInfo.from_dict(data)
        print("  ✓ Token loaded into memory")
        
        # Verify
        if memory_manager.is_token_valid():
            print("  ✓ Memory token is valid")
        else:
            print("  ✗ Memory token is invalid")
    
    # Test 3: Environment variable
    print("\n3. Environment Variable:")
    if token:
        os.environ['HIGHGRAVITY_OAUTH_TOKEN'] = token
        print("  ✓ Token set in environment variable")
        print(f"  Token: {os.environ['HIGHGRAVITY_OAUTH_TOKEN'][:30]}...")
    
    # Cleanup
    if os.path.exists(token_file):
        os.unlink(token_file)
        print("\n  ✓ Test token file deleted")


def demo_error_scenarios():
    """Demonstrate OAuth error scenarios."""
    print("\n" + "="*60)
    print("OAUTH ERROR SCENARIOS DEMO")
    print("="*60)
    
    # Test 1: Invalid client ID
    print("\n1. Invalid Client ID:")
    invalid_config = OAuthConfig(
        client_id="invalid.client.id",
        token_file="invalid_tokens.json"
    )
    
    invalid_manager = OAuthTokenManager(invalid_config)
    token = invalid_manager.get_token()
    
    if token:
        print("  ✗ Unexpectedly got token")
    else:
        print("  ✓ Failed to get token (expected)")
    
    # Test 2: Invalid redirect URI
    print("\n2. Invalid Redirect URI:")
    invalid_uri_config = OAuthConfig(
        redirect_uri="http://invalid.example.com/callback",
        token_file="invalid_uri_tokens.json"
    )
    
    invalid_uri_manager = OAuthTokenManager(invalid_uri_config)
    token = invalid_uri_manager.get_token()
    
    if token:
        print("  ✗ Unexpectedly got token")
    else:
        print("  ✓ Failed to get token (expected)")
    
    # Test 3: Expired token
    print("\n3. Expired Token:")
    expired_config = OAuthConfig(token_file="expired_tokens.json")
    expired_manager = OAuthTokenManager(expired_config)
    
    # Create expired token manually
    expired_token = TokenInfo(
        access_token="ya29.test_expired_token",
        expires_in=-3600,  # Expired 1 hour ago
        obtained_at=time.time() - 7200  # Obtained 2 hours ago
    )
    
    expired_manager._current_token = expired_token
    print(f"  Token expired: {expired_token.is_expired}")
    
    # Try to get token (should refresh)
    token = expired_manager.get_token()
    
    if token and not expired_manager.is_token_valid():
        print("  ✓ Detected expired token")
    else:
        print("  ✗ Did not detect expired token")
    
    # Cleanup
    for test_file in ["invalid_tokens.json", "invalid_uri_tokens.json", "expired_tokens.json"]:
        if os.path.exists(test_file):
            os.unlink(test_file)


def demo_with_standalone_api():
    """Demonstrate OAuth integration with StandaloneHighGravityAPI."""
    print("\n" + "="*60)
    print("OAUTH WITH STANDALONE API DEMO")
    print("="*60)
    
    # Method 1: Auto-acquire token
    print("\n1. Auto-acquire token:")
    api1 = StandaloneHighGravityAPI(auto_acquire_token=True)
    
    try:
        api1.connect()
        print("  ✓ Connected with auto-acquired token")
        
        status = api1.get_status()
        print(f"  Has token: {status['has_token']}")
        if 'token_info' in status:
            print(f"  Token valid: {status['token_info']['valid']}")
        
        api1.disconnect()
        
    except Exception as e:
        print(f"  ✗ Failed: {e}")
    
    # Method 2: Manual token
    print("\n2. Manual token management:")
    
    # First get a token
    oauth_config = OAuthConfig(token_file="manual_tokens.json")
    token_manager = OAuthTokenManager(oauth_config)
    token = token_manager.get_token()
    
    if token:
        print("  ✓ Acquired token manually")
        
        # Use token with API
        api2 = StandaloneHighGravityAPI(oauth_token=token, auto_acquire_token=False)
        
        try:
            api2.connect()
            print("  ✓ Connected with manual token")
            
            # Test backend call
            response = api2.backend_call(
                service="google.internal.cloud.code.v1internal.CloudCode",
                method="GetUserStatus"
            )
            
            if response and response.is_success:
                print("  ✓ Backend call successful")
            else:
                print("  ✗ Backend call failed")
            
            api2.disconnect()
            
        except Exception as e:
            print(f"  ✗ Failed: {e}")
    
    # Method 3: Token refresh
    print("\n3. Token refresh with API:")
    api3 = StandaloneHighGravityAPI(auto_acquire_token=True)
    
    try:
        api3.connect()
        print("  ✓ Connected")
        
        # Force token refresh
        if api3.acquire_token():
            print("  ✓ Token refreshed")
        else:
            print("  ✗ Token refresh failed")
        
        api3.disconnect()
        
    except Exception as e:
        print(f"  ✗ Failed: {e}")
    
    # Cleanup
    if os.path.exists("manual_tokens.json"):
        os.unlink("manual_tokens.json")
        print("\n  ✓ Manual token file deleted")


if __name__ == '__main__':
    demo_oauth_flow()
    demo_multiple_profiles()
    demo_token_storage()
    demo_error_scenarios()
    demo_with_standalone_api()
    
    print("\n" + "="*60)
    print("OAuth flow examples complete!")
    print("="*60)
    
    print("\nNote: Some demos require manual OAuth authentication.")
    print("The browser will open for you to authenticate with Google.")

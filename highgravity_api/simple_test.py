"""Simple test runner without pytest dependencies."""

import sys
import os
import tempfile
import json
import time
from pathlib import Path

# Add the parent directory to Python path
parent_dir = Path(__file__).parent.parent
sys.path.insert(0, str(parent_dir))


def test_imports():
    """Test all imports work."""
    print("Testing imports...")
    
    try:
        # Test main package import
        import highgravity_api
        print("✓ Main package import successful")
        
        # Test standalone API import
        from highgravity_api import StandaloneHighGravityAPI
        print("✓ Standalone API import successful")
        
        # Test all module imports
        modules = [
            'config',
            'standalone_config',
            'oauth_token_manager',
            'direct_backend',
            'local_lsp',
            'standalone_api',
            'connection',
            'routing',
            'evasion',
            'telemetry',
            'monitor'
        ]
        
        for module in modules:
            try:
                __import__(f'highgravity_api.{module}')
                print(f"✓ Module {module} import successful")
            except ImportError as e:
                print(f"✗ Module {module} import failed: {e}")
                return False
        
        return True
        
    except ImportError as e:
        print(f"✗ Import check failed: {e}")
        return False


def test_config():
    """Test configuration classes."""
    print("\nTesting configuration...")
    
    try:
        from highgravity_api.config import EvasionConfig, TelemetryConfig, MonitorConfig, APIConfig
        from highgravity_api.standalone_config import StandaloneConfig, OAuthConfig
        
        # Test EvasionConfig
        config = EvasionConfig()
        assert config.jitter_enabled is True
        print("✓ EvasionConfig creation successful")
        
        # Test StandaloneConfig
        config = StandaloneConfig()
        assert config.backend_host == "daily-cloudcode-pa.googleapis.com"
        print("✓ StandaloneConfig creation successful")
        
        # Test OAuthConfig
        config = OAuthConfig()
        assert config.client_id is not None
        print("✓ OAuthConfig creation successful")
        
        # Test serialization
        data = config.to_dict()
        assert isinstance(data, dict)
        print("✓ Configuration serialization successful")
        
        return True
        
    except Exception as e:
        print(f"✗ Configuration test failed: {e}")
        return False


def test_oauth():
    """Test OAuth components."""
    print("\nTesting OAuth components...")
    
    try:
        from highgravity_api.oauth_token_manager import TokenInfo, OAuthTokenManager
        from highgravity_api.standalone_config import OAuthConfig
        
        # Test TokenInfo
        token = TokenInfo(
            access_token="ya29.test_token_1234567890abcdefghijklmnopqrstuvwxyz1234567890abcdefghijklmnopqrstuvwxyz1234567890abcdefghijklmnopqrstuvwxyz",
            expires_in=3600,
            refresh_token="refresh_123"
        )
        
        assert token.access_token == "ya29.test_token_1234567890abcdefghijklmnopqrstuvwxyz1234567890abcdefghijklmnopqrstuvwxyz1234567890abcdefghijklmnopqrstuvwxyz"
        assert token.token_type == "Bearer"
        print(f"Token length: {len(token.access_token)}")
        print(f"Token validation: is_valid={token.is_valid}, is_expired={token.is_expired}")
        assert token.is_valid is True
        print("✓ TokenInfo creation successful")
        
        # Test token serialization
        data = token.to_dict()
        assert isinstance(data, dict)
        loaded_token = TokenInfo.from_dict(data)
        assert loaded_token.access_token == token.access_token
        print("✓ TokenInfo serialization successful")
        
        # Test OAuthTokenManager creation
        oauth_config = OAuthConfig()
        manager = OAuthTokenManager(oauth_config)
        assert manager.config == oauth_config
        print("✓ OAuthTokenManager creation successful")
        
        return True
        
    except Exception as e:
        print(f"✗ OAuth test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_backend():
    """Test backend components."""
    print("\nTesting backend components...")
    
    try:
        from highgravity_api.direct_backend import DirectBackendClient, GrpcResponse
        
        # Test DirectBackendClient
        client = DirectBackendClient()
        assert client.host == "daily-cloudcode-pa.googleapis.com"
        assert client.port == 443
        assert client.use_tls is True
        print("✓ DirectBackendClient creation successful")
        
        # Test GrpcResponse
        response = GrpcResponse(status="0", message="OK")
        assert response.is_success is True
        assert response.status_text == "OK"
        print("✓ GrpcResponse creation successful")
        
        # Test error response
        error_response = GrpcResponse(status="7", message="Permission denied")
        assert error_response.is_success is False
        assert error_response.status_text == "PERMISSION_DENIED"
        print("✓ Error response handling successful")
        
        return True
        
    except Exception as e:
        print(f"✗ Backend test failed: {e}")
        return False


def test_lsp():
    """Test LSP components."""
    print("\nTesting LSP components...")
    
    try:
        from highgravity_api.local_lsp import LocalLSPServer, LSPRequest, LSPResponse
        
        # Test LocalLSPServer
        server = LocalLSPServer()
        assert server.host == "127.0.0.1"
        assert server._running is False
        print("✓ LocalLSPServer creation successful")
        
        # Test LSPRequest
        request = LSPRequest(
            id="test_id",
            method="textDocument/completion",
            params={"test": "param"},
            timestamp=time.time()
        )
        
        assert request.id == "test_id"
        assert request.method == "textDocument/completion"
        print("✓ LSPRequest creation successful")
        
        # Test LSPResponse
        response = LSPResponse(
            id="test_id",
            result={"completions": []},
            error=None,
            timestamp=time.time()
        )
        
        assert response.id == "test_id"
        assert response.result == {"completions": []}
        print("✓ LSPResponse creation successful")
        
        # Test serialization
        request_data = request.to_dict()
        assert "jsonrpc" in request_data
        assert request_data["method"] == "textDocument/completion"
        print("✓ LSP message serialization successful")
        
        return True
        
    except Exception as e:
        print(f"✗ LSP test failed: {e}")
        return False


def test_standalone_api():
    """Test standalone API."""
    print("\nTesting standalone API...")
    
    try:
        from highgravity_api.standalone_api import StandaloneHighGravityAPI
        from highgravity_api.standalone_config import StandaloneConfig
        
        # Test API creation
        api = StandaloneHighGravityAPI()
        assert api.config.backend_host == "daily-cloudcode-pa.googleapis.com"
        assert api._connected is False
        print("✓ StandaloneHighGravityAPI creation successful")
        
        # Test API with config
        config = StandaloneConfig(
            backend_host="test.example.com",
            oauth_token="test_token"
        )
        
        api = StandaloneHighGravityAPI(config=config)
        assert api.config.backend_host == "test.example.com"
        assert api.config.oauth_token == "test_token"
        print("✓ StandaloneHighGravityAPI with config successful")
        
        # Test status
        status = api.get_status()
        assert isinstance(status, dict)
        assert "connected" in status
        assert status["connected"] is False
        print("✓ API status retrieval successful")
        
        return True
        
    except Exception as e:
        print(f"✗ Standalone API test failed: {e}")
        return False


def test_integration():
    """Test integration scenarios."""
    print("\nTesting integration scenarios...")
    
    try:
        from highgravity_api import StandaloneHighGravityAPI, StandaloneConfig, OAuthConfig
        
        # Test configuration file operations
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.json') as f:
            config_file = f.name
        
        try:
            # Create config
            config = StandaloneConfig(
                backend_host="integration.test.com",
                auto_acquire_token=False,
                oauth_token="integration_token"
            )
            
            # Save to file
            config.save(config_file)
            print("✓ Configuration save successful")
            
            # Load from file
            loaded_config = StandaloneConfig.load(config_file)
            assert loaded_config.backend_host == "integration.test.com"
            assert loaded_config.oauth_token == "integration_token"
            print("✓ Configuration load successful")
            
        finally:
            if os.path.exists(config_file):
                os.unlink(config_file)
        
        # Test environment variables
        os.environ['HIGHGRAVITY_BACKEND_HOST'] = "env.test.com"
        os.environ['HIGHGRAVITY_OAUTH_TOKEN'] = "env_token"
        
        try:
            env_config = StandaloneConfig.from_env_vars()
            assert env_config.backend_host == "env.test.com"
            assert env_config.oauth_token == "env_token"
            print("✓ Environment variable configuration successful")
            
        finally:
            # Clean up environment
            for key in ['HIGHGRAVITY_BACKEND_HOST', 'HIGHGRAVITY_OAUTH_TOKEN']:
                if key in os.environ:
                    del os.environ[key]
        
        return True
        
    except Exception as e:
        print(f"✗ Integration test failed: {e}")
        return False


def main():
    """Run all tests."""
    print("HIGHGRAVITY API - Simple Test Suite")
    print("=" * 50)
    
    tests = [
        test_imports,
        test_config,
        test_oauth,
        test_backend,
        test_lsp,
        test_standalone_api,
        test_integration
    ]
    
    passed = 0
    failed = 0
    
    for test in tests:
        try:
            if test():
                passed += 1
            else:
                failed += 1
        except Exception as e:
            print(f"✗ Test {test.__name__} crashed: {e}")
            failed += 1
    
    print("\n" + "=" * 50)
    print(f"Test Results: {passed} passed, {failed} failed")
    
    if failed == 0:
        print("✓ All tests passed!")
        return True
    else:
        print("✗ Some tests failed!")
        return False


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)

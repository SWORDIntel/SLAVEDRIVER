"""CLI module for HIGHGRAVITY API."""

import argparse
import sys
import json
from pathlib import Path

# Add the parent directory to Python path
parent_dir = Path(__file__).parent.parent
sys.path.insert(0, str(parent_dir))

from highgravity_api import StandaloneHighGravityAPI, StandaloneConfig, OAuthConfig


def test_main():
    """Main test function for CLI."""
    print("HIGHGRAVITY API CLI Test")
    print("=" * 40)
    
    # Test basic imports
    try:
        from highgravity_api import StandaloneHighGravityAPI, StandaloneConfig
        print("✓ Imports successful")
    except ImportError as e:
        print(f"✗ Import failed: {e}")
        return False
    
    # Test configuration
    try:
        config = StandaloneConfig()
        print(f"✓ Default config created: {config.backend_host}")
    except Exception as e:
        print(f"✗ Config creation failed: {e}")
        return False
    
    # Test API creation
    try:
        api = StandaloneHighGravityAPI(config=config)
        print("✓ API instance created")
    except Exception as e:
        print(f"✗ API creation failed: {e}")
        return False
    
    print("✓ All CLI tests passed!")
    return True


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="HIGHGRAVITY API Command Line Interface"
    )
    parser.add_argument(
        "command",
        choices=["test", "info", "version"],
        help="Command to run"
    )
    parser.add_argument(
        "--config",
        type=str,
        help="Configuration file path"
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Verbose output"
    )
    
    args = parser.parse_args()
    
    if args.command == "test":
        success = test_main()
        sys.exit(0 if success else 1)
    
    elif args.command == "info":
        print("HIGHGRAVITY API Information")
        print("=" * 40)
        
        try:
            from highgravity_api import __version__, __author__
            print(f"Version: {__version__}")
            print(f"Author: {__author__}")
            
            # Check components
            from highgravity_api import (
                StandaloneHighGravityAPI,
                StandaloneConfig,
                OAuthConfig,
                DirectBackendClient,
                LocalLSPServer,
                OAuthTokenManager
            )
            
            print("\nAvailable Components:")
            print("  ✓ StandaloneHighGravityAPI")
            print("  ✓ StandaloneConfig")
            print("  ✓ OAuthConfig")
            print("  ✓ DirectBackendClient")
            print("  ✓ LocalLSPServer")
            print("  ✓ OAuthTokenManager")
            
        except ImportError as e:
            print(f"Error importing components: {e}")
            sys.exit(1)
    
    elif args.command == "version":
        try:
            from highgravity_api import __version__
            print(__version__)
        except ImportError:
            print("Unknown version")
            sys.exit(1)


if __name__ == "__main__":
    main()

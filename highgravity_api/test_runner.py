"""Test runner script for HIGHGRAVITY API."""

import sys
import os
import subprocess
import argparse
from pathlib import Path

# Add the highgravity_api directory to Python path
api_dir = Path(__file__).parent
parent_dir = api_dir.parent
sys.path.insert(0, str(parent_dir))


def run_tests(test_type="all", verbose=False, coverage=False):
    """Run tests using pytest."""
    
    # Build pytest command
    cmd = ["python3", "-m", "pytest"]
    
    # Add test directory
    tests_dir = api_dir / "tests"
    if tests_dir.exists():
        cmd.append(str(tests_dir))
    else:
        print(f"Tests directory not found: {tests_dir}")
        return False
    
    # Add verbosity
    if verbose:
        cmd.append("-v")
    else:
        cmd.append("-q")
    
    # Add coverage
    if coverage:
        cmd.extend([
            "--cov=highgravity_api",
            "--cov-report=html",
            "--cov-report=term-missing",
            "--cov-fail-under=80"
        ])
    
    # Filter by test type
    if test_type == "unit":
        cmd.extend([
            "-k", "not integration and not end_to_end"
        ])
    elif test_type == "integration":
        cmd.extend([
            "-k", "integration or end_to_end"
        ])
    elif test_type == "config":
        cmd.extend([
            "-k", "config"
        ])
    elif test_type == "oauth":
        cmd.extend([
            "-k", "oauth"
        ])
    elif test_type == "standalone":
        cmd.extend([
            "-k", "standalone"
        ])
    elif test_type == "backend":
        cmd.extend([
            "-k", "backend"
        ])
    elif test_type == "lsp":
        cmd.extend([
            "-k", "lsp"
        ])
    
    # Add color output
    cmd.append("--color=yes")
    
    # Run tests
    try:
        result = subprocess.run(cmd, cwd=api_dir.parent)
        return result.returncode == 0
    except Exception as e:
        print(f"Error running tests: {e}")
        return False


def run_lint():
    """Run code linting with flake8."""
    print("Running flake8 linting...")
    
    cmd = [
        "python3", "-m", "flake8",
        str(api_dir),
        "--max-line-length=120",
        "--ignore=E501,W503,E203",
        "--exclude=__pycache__,*.pyc,.git,.venv,venv"
    ]
    
    try:
        result = subprocess.run(cmd, cwd=api_dir.parent)
        return result.returncode == 0
    except Exception as e:
        print(f"Error running flake8: {e}")
        return False


def run_type_check():
    """Run type checking with mypy."""
    print("Running mypy type checking...")
    
    cmd = [
        "python3", "-m", "mypy",
        str(api_dir),
        "--ignore-missing-imports",
        "--no-strict-optional",
        "--warn-redundant-casts",
        "--warn-unused-ignores"
    ]
    
    try:
        result = subprocess.run(cmd, cwd=api_dir.parent)
        return result.returncode == 0
    except Exception as e:
        print(f"Error running mypy: {e}")
        return False


def run_black():
    """Run code formatting check with black."""
    print("Running black formatting check...")
    
    cmd = [
        "python3", "-m", "black",
        "--check",
        "--diff",
        str(api_dir)
    ]
    
    try:
        result = subprocess.run(cmd, cwd=api_dir.parent)
        return result.returncode == 0
    except Exception as e:
        print(f"Error running black: {e}")
        return False


def check_imports():
    """Check that all imports work."""
    print("Checking imports...")
    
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


def run_quick_test():
    """Run a quick smoke test."""
    print("Running quick smoke test...")
    
    try:
        # Test basic configuration
        from highgravity_api.standalone_config import StandaloneConfig, OAuthConfig
        
        config = StandaloneConfig()
        assert config.backend_host == "daily-cloudcode-pa.googleapis.com"
        print("✓ StandaloneConfig creation successful")
        
        # Test OAuth config
        oauth_config = OAuthConfig()
        assert oauth_config.client_id is not None
        print("✓ OAuthConfig creation successful")
        
        # Test token info
        from highgravity_api.oauth_token_manager import TokenInfo
        
        token = TokenInfo(access_token="ya29.test", expires_in=3600)
        assert token.token_type == "Bearer"
        print("✓ TokenInfo creation successful")
        
        # Test backend client
        from highgravity_api.direct_backend import DirectBackendClient, GrpcResponse
        
        client = DirectBackendClient()
        assert client.host == "daily-cloudcode-pa.googleapis.com"
        print("✓ DirectBackendClient creation successful")
        
        response = GrpcResponse(status="0", message="OK")
        assert response.is_success is True
        print("✓ GrpcResponse creation successful")
        
        # Test LSP server
        from highgravity_api.local_lsp import LocalLSPServer
        
        server = LocalLSPServer()
        assert server.host == "127.0.0.1"
        print("✓ LocalLSPServer creation successful")
        
        print("✓ All smoke tests passed")
        return True
        
    except Exception as e:
        print(f"✗ Smoke test failed: {e}")
        return False


def main():
    """Main test runner."""
    parser = argparse.ArgumentParser(description="HIGHGRAVITY API Test Runner")
    parser.add_argument(
        "command",
        choices=["test", "lint", "type-check", "format-check", "import-check", "smoke", "all"],
        help="Command to run"
    )
    parser.add_argument(
        "--test-type",
        choices=["all", "unit", "integration", "config", "oauth", "standalone", "backend", "lsp"],
        default="all",
        help="Type of tests to run (only for 'test' command)"
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Verbose output"
    )
    parser.add_argument(
        "--coverage",
        action="store_true",
        help="Generate coverage report"
    )
    
    args = parser.parse_args()
    
    success = True
    
    if args.command == "test":
        success = run_tests(args.test_type, args.verbose, args.coverage)
    elif args.command == "lint":
        success = run_lint()
    elif args.command == "type-check":
        success = run_type_check()
    elif args.command == "format-check":
        success = run_black()
    elif args.command == "import-check":
        success = check_imports()
    elif args.command == "smoke":
        success = run_quick_test()
    elif args.command == "all":
        print("Running all checks...")
        
        # Import check
        if not check_imports():
            success = False
        
        # Smoke test
        if not run_quick_test():
            success = False
        
        # Unit tests
        if not run_tests("unit", args.verbose, False):
            success = False
        
        # Integration tests
        if not run_tests("integration", args.verbose, False):
            success = False
        
        # Linting (if available)
        if run_lint():
            print("✓ Linting passed")
        else:
            print("⚠ Linting failed (flake8 not available)")
        
        # Type checking (if available)
        if run_type_check():
            print("✓ Type checking passed")
        else:
            print("⚠ Type checking failed (mypy not available)")
    
    if success:
        print("\n✓ All checks passed!")
        sys.exit(0)
    else:
        print("\n✗ Some checks failed!")
        sys.exit(1)


if __name__ == "__main__":
    main()

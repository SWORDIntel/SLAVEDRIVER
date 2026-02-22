"""Example of secure configuration and OAuth with valid scopes."""

import sys
import os
from pathlib import Path

# Add parent directory to path
parent_dir = Path(__file__).parent.parent
sys.path.insert(0, str(parent_dir))

from highgravity_api.secure_config import SecureConfigManager, HighGravityConfig
from highgravity_api.custom_url_handler import PerWindowOAuthManager
from highgravity_api.config_menu import ConfigMenu


def example_secure_config():
    """Example of secure configuration management."""
    
    print("=== Secure Configuration Example ===\n")
    
    # Create config manager
    config_manager = SecureConfigManager()
    
    print("1. Default Configuration:")
    print(f"   Backend: {config_manager.config.backend_host}:{config_manager.config.backend_port}")
    print(f"   OAuth Client ID: {config_manager.config.oauth.client_id}")
    print(f"   Default Scopes: {config_manager.config.oauth.scopes}")
    print(f"   Encryption: {config_manager.config.use_encryption}")
    print(f"   TPM: {config_manager.config.use_tpm}")
    print()
    
    # Test scope validation
    print("2. Testing OAuth Scopes:")
    try:
        # Try to add invalid scope
        invalid_scopes = ["openid", "https://www.googleapis.com/auth/cloudcode"]
        config_manager.set_oauth_scopes(invalid_scopes)
        print("   ✗ Should have failed with invalid scope")
    except ValueError as e:
        print(f"   ✓ Correctly rejected invalid scopes: {e}")
    
    try:
        # Set valid scopes
        valid_scopes = [
            "openid",
            "https://www.googleapis.com/auth/userinfo.email",
            "https://www.googleapis.com/auth/userinfo.profile"
        ]
        config_manager.set_oauth_scopes(valid_scopes)
        print(f"   ✓ Set valid scopes: {valid_scopes}")
    except ValueError as e:
        print(f"   ✗ Unexpected error: {e}")
    
    print()
    
    # Test user credentials
    print("3. Testing User Credentials:")
    config_manager.set_user_credentials(
        username="testuser",
        email="test@example.com",
        password="testpass123",
        auto_auth=True
    )
    
    print(f"   ✓ Set username: {config_manager.config.user.username}")
    print(f"   ✓ Set email: {config_manager.config.user.email}")
    print(f"   ✓ Password encrypted: {'*' * 8 if config_manager.config.user.password else 'None'}")
    print(f"   ✓ Auto-auth: {config_manager.config.user.auto_auth}")
    
    # Test password retrieval
    stored_password = config_manager.get_stored_password()
    print(f"   ✓ Retrieved password: {stored_password}")
    
    print()
    
    # Test configuration export/import
    print("4. Testing Export/Import:")
    
    # Export without secrets
    export_file = "/tmp/highgravity_config_public.json"
    config_manager.export_config(export_file, include_secrets=False)
    print(f"   ✓ Exported config without secrets to {export_file}")
    
    # Export with secrets
    export_file_secrets = "/tmp/highgravity_config_private.json"
    config_manager.export_config(export_file_secrets, include_secrets=True)
    print(f"   ✓ Exported config with secrets to {export_file_secrets}")
    
    print()
    
    return config_manager


def example_oauth_with_valid_scopes():
    """Example of OAuth with valid scopes only."""
    
    print("=== OAuth with Valid Scopes Example ===\n")
    
    # Create config with valid scopes
    config_manager = SecureConfigManager()
    
    # Set only valid scopes (remove cloudcode scope which is invalid)
    valid_scopes = [
        "openid",
        "https://www.googleapis.com/auth/userinfo.email",
        "https://www.googleapis.com/auth/userinfo.profile"
    ]
    
    try:
        config_manager.set_oauth_scopes(valid_scopes)
        print(f"✓ Set valid OAuth scopes:")
        for scope in valid_scopes:
            print(f"   - {scope}")
        print()
    except ValueError as e:
        print(f"✗ Error setting scopes: {e}")
        return None
    
    # Create OAuth manager with valid config
    oauth_manager = PerWindowOAuthManager()
    
    print("1. Registering windows for OAuth:")
    windows = [
        {"id": "vscode_main", "title": "VS Code - Main Editor"},
        {"id": "vscode_terminal", "title": "VS Code - Terminal"},
        {"id": "browser", "title": "Web Browser"}
    ]
    
    for window in windows:
        handler_id = oauth_manager.register_window(
            window_id=window["id"],
            window_title=window["title"]
        )
        print(f"   ✓ Registered: {window['title']}")
    
    print()
    
    print("2. OAuth Configuration:")
    print(f"   Client ID: {oauth_manager.oauth_config.client_id}")
    print(f"   Redirect URI: {oauth_manager.oauth_config.redirect_uri}")
    print(f"   Auth URI: {oauth_manager.oauth_config.auth_uri}")
    print(f"   Scopes: {oauth_manager.oauth_config.scopes}")
    print()
    
    print("3. Testing Auth URL Generation:")
    auth_url = oauth_manager._build_auth_url(valid_scopes)
    print(f"   Auth URL: {auth_url[:100]}...")
    print()
    
    print("4. Simulating OAuth Flow (without browser):")
    
    # Test launching auth for first window
    if oauth_manager.launch_auth_for_window("vscode_main"):
        print("   ✓ Auth flow launched for VS Code Main Editor")
        print("   (In real usage, this would open a browser)")
    else:
        print("   ✗ Failed to launch auth flow")
    
    print()
    
    # Show status
    status = oauth_manager.get_status()
    print("5. OAuth Manager Status:")
    print(f"   Active windows: {status['active_windows']}")
    print(f"   Handler count: {status['token_count']}")
    print()
    
    return oauth_manager


def example_config_menu_usage():
    """Example of using the configuration menu."""
    
    print("=== Configuration Menu Example ===\n")
    
    print("The configuration menu provides an interactive way to:")
    print("1. Configure OAuth settings with valid scopes only")
    print("2. Set up user credentials with encrypted storage")
    print("3. Configure backend settings")
    print("4. Toggle features on/off")
    print("5. Enable encryption and TPM support")
    print("6. Export/import configurations")
    print()
    
    print("To run the interactive menu:")
    print("  python3 highgravity_api/config_menu.py")
    print()
    
    print("Menu features:")
    print("- OAuth scope validation (prevents invalid_scope errors)")
    print("- Encrypted password storage (optional TPM support)")
    print("- Auto-auth configuration")
    print("- Per-window OAuth management")
    print("- Configuration export/import")
    print()
    
    # Show a sample of what the menu would validate
    config_manager = SecureConfigManager()
    
    print("Valid OAuth Scopes:")
    valid_scopes = [
        "openid",
        "https://www.googleapis.com/auth/userinfo.email", 
        "https://www.googleapis.com/auth/userinfo.profile"
    ]
    
    for scope in valid_scopes:
        print(f"  ✓ {scope}")
    
    print()
    print("Invalid OAuth Scope (will be rejected):")
    print("  ✗ https://www.googleapis.com/auth/cloudcode")
    print()
    
    print("Note: The 'cloudcode' scope is not available for public OAuth clients.")
    print("      Use the userinfo scopes instead for basic profile access.")
    print()


def example_batch_window_auth():
    """Example of batch window registration without opening all at once."""
    
    print("=== Batch Window Registration Example ===\n")
    
    config_manager = SecureConfigManager()
    oauth_manager = PerWindowOAuthManager()
    
    # Define windows to register
    windows_to_register = [
        {"id": "editor_1", "title": "Main Editor", "priority": "high"},
        {"id": "editor_2", "title": "Secondary Editor", "priority": "medium"},
        {"id": "terminal_1", "title": "Terminal 1", "priority": "high"},
        {"id": "terminal_2", "title": "Terminal 2", "priority": "low"},
        {"id": "preview", "title": "Preview Pane", "priority": "medium"},
        {"id": "debugger", "title": "Debugger", "priority": "low"}
    ]
    
    print("1. Registering windows (no auth launched yet):")
    
    registered_windows = []
    
    for window in windows_to_register:
        handler_id = oauth_manager.register_window(
            window_id=window["id"],
            window_title=window["title"]
        )
        registered_windows.append(window)
        print(f"   ✓ Registered: {window['title']} ({window['priority']} priority)")
    
    print()
    print(f"   Total windows registered: {len(registered_windows)}")
    print()
    
    print("2. Launching auth for high priority windows only:")
    
    high_priority_windows = [w for w in registered_windows if w["priority"] == "high"]
    
    for window in high_priority_windows:
        if oauth_manager.launch_auth_for_window(window["id"]):
            print(f"   ✓ Launched auth for: {window['title']}")
        else:
            print(f"   ✗ Failed to launch auth for: {window['title']}")
    
    print()
    print("3. Remaining windows (auth not launched):")
    
    remaining_windows = [w for w in registered_windows if w["priority"] != "high"]
    
    for window in remaining_windows:
        print(f"   ○ {window['title']} ({window['priority']} priority)")
    
    print()
    print("4. Status after selective auth launch:")
    
    status = oauth_manager.get_status()
    print(f"   Registered handlers: {len(status['handlers'])}")
    print(f"   Windows with auth launched: {len([h for h in status['handlers'].values() if 'launched_at' in h])}")
    
    print()
    print("5. To launch auth for remaining windows when needed:")
    
    for window in remaining_windows:
        print(f"   oauth_manager.launch_auth_for_window('{window['id']}')")
    
    print()
    
    return oauth_manager


if __name__ == "__main__":
    print("HIGHGRAVITY API - Secure Configuration and OAuth Examples")
    print("=" * 60)
    print()
    
    # Run examples
    example_secure_config()
    print("=" * 60)
    print()
    
    example_oauth_with_valid_scopes()
    print("=" * 60)
    print()
    
    example_config_menu_usage()
    print("=" * 60)
    print()
    
    example_batch_window_auth()
    
    print("\n" + "=" * 60)
    print("Examples Complete!")
    print()
    print("Key improvements:")
    print("✓ Fixed OAuth scope validation (no more invalid_scope errors)")
    print("✓ Secure credential storage with encryption")
    print("✓ Interactive configuration menu")
    print("✓ Batch window registration without opening all at once")
    print("✓ TPM support for enhanced security")
    print("✓ Configuration export/import functionality")

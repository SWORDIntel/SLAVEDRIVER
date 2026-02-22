"""Example of custom URL handler with per-window OAuth registration."""

import sys
import os
from pathlib import Path

# Add parent directory to path
parent_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(parent_dir))

import time
import threading
from highgravity_api.custom_url_handler import PerWindowOAuthManager, CustomURLHandler
from highgravity_api.standalone_config import OAuthConfig


def example_per_window_oauth():
    """Example of per-window OAuth registration."""
    
    # Create OAuth config
    oauth_config = OAuthConfig(
        client_id="77185425430.apps.googleusercontent.com",
        scopes=["openid", "email", "profile", "https://www.googleapis.com/auth/cloudcode"]
    )
    
    # Create per-window OAuth manager
    oauth_manager = PerWindowOAuthManager(oauth_config)
    
    # Register multiple windows
    windows = [
        {"id": "vscode_window_1", "title": "VS Code - Project 1"},
        {"id": "vscode_window_2", "title": "VS Code - Project 2"},
        {"id": "terminal_window", "title": "Terminal Session"},
        {"id": "web_ide", "title": "Web IDE"}
    ]
    
    handler_ids = {}
    
    print("Registering windows for OAuth...")
    for window in windows:
        handler_id = oauth_manager.register_window(
            window_id=window["id"],
            window_title=window["title"]
        )
        handler_ids[window["id"]] = handler_id
        print(f"✓ Registered window: {window['title']} (ID: {window['id']})")
    
    # Set default handler (for fallback)
    oauth_manager.url_handler.set_default_handler(handler_ids["vscode_window_1"])
    
    print(f"\nActive handlers: {len(handler_ids)}")
    
    # Simulate launching OAuth for different windows
    print("\nLaunching OAuth flows...")
    
    # Launch for first VS Code window
    if oauth_manager.launch_auth_for_window("vscode_window_1"):
        print("✓ Launched OAuth for VS Code Window 1")
    
    # Launch for terminal window
    if oauth_manager.launch_auth_for_window("terminal_window"):
        print("✓ Launched OAuth for Terminal Window")
    
    # Show status
    status = oauth_manager.get_status()
    print(f"\nStatus: {json.dumps(status, indent=2)}")
    
    return oauth_manager


def example_custom_url_handler():
    """Example of custom URL handler usage."""
    
    handler = CustomURLHandler()
    
    # Token storage for demo
    received_tokens = {}
    
    def create_token_callback(window_id: str):
        """Create a token callback for a window."""
        def token_callback(auth_code: str, query_params: dict):
            print(f"🔑 Received token for window: {window_id}")
            print(f"   Auth code: {auth_code[:20]}...")
            received_tokens[window_id] = auth_code
        return token_callback
    
    # Register handlers for different windows
    windows = [
        {"id": "editor_1", "title": "Main Editor", "url": "http://localhost:8080/callback"},
        {"id": "editor_2", "title": "Secondary Editor", "url": "http://localhost:8081/callback"},
        {"id": "debug_console", "title": "Debug Console", "url": "http://localhost:8082/callback"}
    ]
    
    print("Registering custom URL handlers...")
    
    for window in windows:
        handler_id = handler.register_handler(
            window_id=window["id"],
            callback_url=window["url"],
            token_callback=create_token_callback(window["id"]),
            window_title=window["title"]
        )
        print(f"✓ Registered: {window['title']} -> {window['url']}")
    
    # Set default handler
    handler.set_default_handler(handler.get_handler_for_window("editor_1"))
    
    # Simulate callback handling
    print("\nSimulating OAuth callbacks...")
    
    callbacks = [
        "http://localhost:8080/callback?code=abc123&state=editor_1_123456",
        "http://localhost:8081/callback?code=def456&state=editor_2_123457",
        "http://localhost:8082/callback?code=ghi789&state=debug_console_123458"
    ]
    
    for callback_url in callbacks:
        if handler.handle_callback(callback_url):
            print(f"✓ Handled: {callback_url[:50]}...")
        else:
            print(f"✗ Failed to handle: {callback_url[:50]}...")
    
    # Show received tokens
    print(f"\nReceived tokens: {list(received_tokens.keys())}")
    
    # Cleanup demo
    print("\nCleaning up expired handlers...")
    cleaned = handler.cleanup_expired_handlers()
    print(f"Cleaned up {cleaned} handlers")
    
    return handler


def example_fast_auth_switching():
    """Example of fast authentication switching between windows."""
    
    oauth_config = OAuthConfig()
    oauth_manager = PerWindowOAuthManager(oauth_config)
    
    # Register many windows quickly
    window_count = 10
    print(f"Registering {window_count} windows for fast auth...")
    
    for i in range(window_count):
        window_id = f"window_{i}"
        handler_id = oauth_manager.register_window(
            window_id=window_id,
            window_title=f"Window {i+1}"
        )
        
        # Immediately launch auth for some windows
        if i % 3 == 0:  # Launch for every 3rd window
            oauth_manager.launch_auth_for_window(window_id)
            print(f"✓ Window {i+1}: Auth launched")
        else:
            print(f"✓ Window {i+1}: Registered (no auth)")
    
    # Show handler selection speed
    print("\nTesting handler selection speed...")
    
    test_windows = [f"window_{i}" for i in range(window_count)]
    start_time = time.time()
    
    for window_id in test_windows:
        handler_id = oauth_manager.url_handler.get_handler_for_window(window_id)
        # Simulate quick operation
        time.sleep(0.001)  # 1ms simulation
    
    end_time = time.time()
    total_time = end_time - start_time
    
    print(f"✓ Selected handlers for {window_count} windows in {total_time:.3f}s")
    print(f"  Average: {(total_time / window_count * 1000):.2f}ms per selection")
    
    # Test concurrent auth simulation
    print("\nSimulating concurrent auth requests...")
    
    def launch_auth_for_range(start_idx, end_idx):
        """Launch auth for a range of windows."""
        for i in range(start_idx, end_idx):
            window_id = f"window_{i}"
            oauth_manager.launch_auth_for_window(window_id)
            time.sleep(0.01)  # 10ms between launches
    
    # Create multiple threads for concurrent auth
    threads = []
    chunk_size = window_count // 3
    
    for i in range(3):
        start_idx = i * chunk_size
        end_idx = start_idx + chunk_size
        if i == 2:  # Last thread gets remaining
            end_idx = window_count
        
        thread = threading.Thread(target=launch_auth_for_range, args=(start_idx, end_idx))
        threads.append(thread)
        thread.start()
    
    # Wait for all threads
    for thread in threads:
        thread.join()
    
    print("✓ Concurrent auth simulation completed")
    
    # Show final status
    status = oauth_manager.get_status()
    print(f"\nFinal status: {json.dumps(status, indent=2)}")
    
    return oauth_manager


def example_window_specific_tokens():
    """Example of window-specific token management."""
    
    oauth_config = OAuthConfig()
    oauth_manager = PerWindowOAuthManager(oauth_config)
    
    # Register windows
    windows = ["main_editor", "preview_pane", "terminal", "debug_panel"]
    
    for window_id in windows:
        oauth_manager.register_window(window_id, f"Window - {window_id}")
    
    print("Simulating token acquisition for different windows...")
    
    # Simulate different tokens for each window
    from highgravity_api.oauth_token_manager import TokenInfo
    
    tokens = {
        "main_editor": TokenInfo(
            access_token="ya29.main_editor_token_very_long_string_here_for_validation",
            expires_in=3600,
            refresh_token="refresh_main"
        ),
        "preview_pane": TokenInfo(
            access_token="ya29.preview_pane_token_very_long_string_here_for_validation",
            expires_in=1800,
            refresh_token="refresh_preview"
        ),
        "terminal": TokenInfo(
            access_token="ya29.terminal_token_very_long_string_here_for_validation",
            expires_in=7200,
            refresh_token="refresh_terminal"
        ),
        "debug_panel": TokenInfo(
            access_token="ya29.debug_panel_token_very_long_string_here_for_validation",
            expires_in=900,
            refresh_token="refresh_debug"
        )
    }
    
    # Set tokens for each window
    for window_id, token in tokens.items():
        oauth_manager.set_window_token(window_id, token)
        print(f"✓ Set token for {window_id}")
    
    # Test token retrieval
    print("\nTesting token retrieval...")
    
    for window_id in windows:
        token = oauth_manager.get_window_token(window_id)
        if token:
            print(f"✓ {window_id}: Valid token (expires in {token.expires_in}s)")
        else:
            print(f"✗ {window_id}: No token")
    
    # Test token refresh for specific window
    print("\nTesting token refresh for terminal...")
    
    if oauth_manager.refresh_window_token("terminal"):
        print("✓ Terminal token refreshed")
    else:
        print("✗ Terminal token refresh failed")
    
    # Unregister specific window
    print("\nUnregistering debug_panel...")
    
    if oauth_manager.unregister_window("debug_panel"):
        print("✓ Debug panel unregistered")
    
    # Final status
    status = oauth_manager.get_status()
    print(f"\nFinal active windows: {status['active_windows']}")
    
    return oauth_manager


if __name__ == "__main__":
    import json
    
    print("=== Custom URL Handler Examples ===\n")
    
    print("1. Per-Window OAuth Registration")
    print("-" * 40)
    example_per_window_oauth()
    
    print("\n2. Custom URL Handler")
    print("-" * 40)
    example_custom_url_handler()
    
    print("\n3. Fast Auth Switching")
    print("-" * 40)
    example_fast_auth_switching()
    
    print("\n4. Window-Specific Tokens")
    print("-" * 40)
    example_window_specific_tokens()
    
    print("\n=== Examples Complete ===")

"""Example of enhanced standalone API with per-window OAuth."""

import time
import json
from highgravity_api.enhanced_standalone_api import EnhancedStandaloneHighGravityAPI
from highgravity_api.standalone_config import StandaloneConfig


def example_enhanced_api():
    """Example of enhanced standalone API usage."""
    
    # Create configuration
    config = StandaloneConfig(
        backend_host="daily-cloudcode-pa.googleapis.com",
        auto_acquire_token=False,  # We'll handle auth manually
        enable_per_window_auth=True
    )
    
    # Create enhanced API instance
    api = EnhancedStandaloneHighGravityAPI(
        config=config,
        window_id="main_window",
        enable_per_window_auth=True
    )
    
    print("=== Enhanced Standalone API Example ===\n")
    
    # Register multiple windows
    windows = [
        {"id": "vscode_main", "title": "VS Code - Main Editor"},
        {"id": "vscode_terminal", "title": "VS Code - Integrated Terminal"},
        {"id": "browser_preview", "title": "Browser Preview Pane"},
        {"id": "debug_console", "title": "Debug Console"}
    ]
    
    print("1. Registering windows for OAuth...")
    handler_ids = {}
    
    for window in windows:
        handler_id = api.register_window_auth(
            window_id=window["id"],
            window_title=window["title"]
        )
        handler_ids[window["id"]] = handler_id
        print(f"✓ Registered: {window['title']} (ID: {window['id']})")
    
    # Show authentication status
    print("\n2. Authentication status...")
    auth_status = api.get_auth_status()
    print(json.dumps(auth_status, indent=2))
    
    # List registered windows
    print("\n3. Registered windows...")
    registered_windows = api.list_registered_windows()
    for window in registered_windows:
        print(f"  {window['window_title']}: {'✓' if window['has_token'] else '○'}")
    
    # Launch auth for specific windows
    print("\n4. Launching OAuth flows...")
    
    # Launch auth for main editor
    if api.launch_auth_for_window("vscode_main"):
        print("✓ Launched OAuth for VS Code Main Editor")
        print("   Please complete authentication in browser...")
    
    # Simulate waiting for auth (in real usage, this would be async)
    print("   (Simulating auth completion...)")
    time.sleep(2)
    
    # Show status after auth
    print("\n5. Status after auth...")
    auth_status = api.get_auth_status()
    print(f"Active windows: {auth_status.get('active_windows', [])}")
    
    # Connect using specific window token
    print("\n6. Connecting with window-specific token...")
    
    try:
        # This would normally connect using the window's token
        # api.connect(window_id="vscode_main")
        print("✓ Would connect using VS Code Main Editor token")
    except Exception as e:
        print(f"✗ Connection failed: {e}")
    
    # Test token management
    print("\n7. Token management...")
    
    # Get token for specific window
    token = api.get_window_token("vscode_main")
    if token:
        print(f"✓ Retrieved token for VS Code Main Editor")
        print(f"  Token valid: {token.is_valid}")
        print(f"  Expires in: {token.expires_in}s")
    else:
        print("○ No token for VS Code Main Editor")
    
    # Refresh token for window
    if api.refresh_window_token("vscode_main"):
        print("✓ Refreshed token for VS Code Main Editor")
    else:
        print("○ Token refresh not needed or failed")
    
    # Cleanup
    print("\n8. Cleanup...")
    
    # Unregister specific window
    if api.unregister_window_auth("debug_console"):
        print("✓ Unregistered Debug Console")
    
    # Cleanup expired handlers
    cleaned = api.cleanup_expired_handlers()
    print(f"✓ Cleaned up {cleaned} expired handlers")
    
    # Final status
    print("\n9. Final status...")
    final_windows = api.list_registered_windows()
    print(f"Remaining windows: {len(final_windows)}")
    
    for window in final_windows:
        print(f"  {window['window_title']}: {'✓' if window['has_token'] else '○'}")
    
    return api


def example_fast_window_switching():
    """Example of fast window switching for auth."""
    
    config = StandaloneConfig(enable_per_window_auth=True)
    api = EnhancedStandaloneHighGravityAPI(config=config)
    
    print("=== Fast Window Switching Example ===\n")
    
    # Register many windows quickly
    window_count = 20
    print(f"Registering {window_count} windows...")
    
    start_time = time.time()
    
    for i in range(window_count):
        window_id = f"window_{i:02d}"
        window_title = f"Window {i+1}"
        
        api.register_window_auth(window_id, window_title)
        
        # Launch auth for some windows
        if i % 5 == 0:  # Every 5th window
            api.launch_auth_for_window(window_id)
    
    registration_time = time.time() - start_time
    
    print(f"✓ Registered {window_count} windows in {registration_time:.3f}s")
    print(f"  Average: {(registration_time / window_count * 1000):.2f}ms per window")
    
    # Test fast window switching
    print("\nTesting fast window switching...")
    
    test_windows = [f"window_{i:02d}" for i in range(0, window_count, 2)]  # Every other window
    
    start_time = time.time()
    
    for window_id in test_windows:
        # Get token for window
        token = api.get_window_token(window_id)
        
        # Simulate quick operation
        time.sleep(0.001)  # 1ms simulation
    
    switching_time = time.time() - start_time
    
    print(f"✓ Switched between {len(test_windows)} windows in {switching_time:.3f}s")
    print(f"  Average: {(switching_time / len(test_windows) * 1000):.2f}ms per switch")
    
    # Show handler performance
    print("\nHandler performance metrics...")
    
    handlers = api.list_registered_windows()
    active_handlers = [h for h in handlers if h['active']]
    
    print(f"Total handlers: {len(handlers)}")
    print(f"Active handlers: {len(active_handlers)}")
    print(f"Handlers with tokens: {len([h for h in handlers if h['has_token']])}")
    
    return api


def example_multi_window_workflow():
    """Example of multi-window workflow."""
    
    config = StandaloneConfig(enable_per_window_auth=True)
    api = EnhancedStandaloneHighGravityAPI(config=config)
    
    print("=== Multi-Window Workflow Example ===\n")
    
    # Simulate a development environment with multiple windows
    dev_windows = [
        {"id": "main_editor", "title": "Main Code Editor", "priority": "high"},
        {"id": "file_explorer", "title": "File Explorer", "priority": "medium"},
        {"id": "terminal", "title": "Integrated Terminal", "priority": "high"},
        {"id": "debug_panel", "title": "Debug Panel", "priority": "low"},
        {"id": "preview", "title": "Live Preview", "priority": "medium"},
        {"id": "search", "title": "Search Results", "priority": "low"}
    ]
    
    print("1. Setting up development environment...")
    
    # Register windows by priority
    high_priority = []
    medium_priority = []
    low_priority = []
    
    for window in dev_windows:
        api.register_window_auth(window["id"], window["title"])
        
        if window["priority"] == "high":
            high_priority.append(window["id"])
        elif window["priority"] == "medium":
            medium_priority.append(window["id"])
        else:
            low_priority.append(window["id"])
        
        print(f"  ✓ {window['title']} ({window['priority']})")
    
    # Launch auth for high priority windows first
    print("\n2. Launching auth by priority...")
    
    print("High priority windows:")
    for window_id in high_priority:
        if api.launch_auth_for_window(window_id):
            print(f"  ✓ Launched auth for {window_id}")
        else:
            print(f"  ✗ Failed to launch auth for {window_id}")
    
    print("\nMedium priority windows:")
    for window_id in medium_priority:
        if api.launch_auth_for_window(window_id):
            print(f"  ✓ Launched auth for {window_id}")
        else:
            print(f"  ○ Skipped {window_id} (will auth later)")
    
    # Simulate workflow
    print("\n3. Simulating development workflow...")
    
    workflow_steps = [
        {"window": "main_editor", "action": "Code completion"},
        {"window": "terminal", "action": "Run command"},
        {"window": "file_explorer", "action": "File operations"},
        {"window": "main_editor", "action": "Code analysis"},
        {"window": "debug_panel", "action": "Debug session"},
        {"window": "preview", "action": "Update preview"}
    ]
    
    for step in workflow_steps:
        window_id = step["window"]
        action = step["action"]
        
        # Check if window has token
        token = api.get_window_token(window_id)
        
        if token:
            print(f"  ✓ {action} in {window_id} (token available)")
        else:
            print(f"  ○ {action} in {window_id} (no token - launching auth)")
            api.launch_auth_for_window(window_id)
    
    # Show final state
    print("\n4. Final workflow state...")
    
    final_status = api.get_auth_status()
    final_windows = api.list_registered_windows()
    
    print(f"Active windows: {final_status.get('active_windows', [])}")
    print(f"Windows with tokens: {len([w for w in final_windows if w['has_token']])}")
    
    print("\nWindow details:")
    for window in final_windows:
        status = "✓" if window['has_token'] else "○"
        token_info = f"(expires: {window['token_expires_in']}s)" if window['has_token'] else "(no token)"
        print(f"  {status} {window['window_title']} {token_info}")
    
    return api


if __name__ == "__main__":
    print("=== Enhanced Standalone API Examples ===\n")
    
    # Run examples
    example_enhanced_api()
    print("\n" + "="*50 + "\n")
    
    example_fast_window_switching()
    print("\n" + "="*50 + "\n")
    
    example_multi_window_workflow()
    
    print("\n=== Examples Complete ===")

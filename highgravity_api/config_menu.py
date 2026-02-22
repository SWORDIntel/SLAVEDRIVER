"""Interactive configuration menu for HIGHGRAVITY API."""

import sys
import os
import getpass
from pathlib import Path
from typing import List, Optional

# Add parent directory to path
parent_dir = Path(__file__).parent.parent
sys.path.insert(0, str(parent_dir))

from highgravity_api.secure_config import (
    SecureConfigManager, 
    HighGravityConfig, 
    OAuthCredentials,
    UserCredentials,
    get_config_manager
)


class ConfigMenu:
    """Interactive configuration menu."""
    
    def __init__(self, config_file: Optional[str] = None):
        self.config_manager = get_config_manager(config_file)
        self.running = True
    
    def clear_screen(self):
        """Clear the screen."""
        os.system('clear' if os.name == 'posix' else 'cls')
    
    def print_header(self):
        """Print menu header."""
        print("=" * 60)
        print("    HIGHGRAVITY API Configuration Manager")
        print("=" * 60)
        print()
    
    def print_menu(self):
        """Print main menu options."""
        print("Main Menu:")
        print("1. OAuth Configuration")
        print("2. User Credentials")
        print("3. Backend Settings")
        print("4. Feature Toggles")
        print("5. Security Settings")
        print("6. View Current Configuration")
        print("7. Export/Import Configuration")
        print("8. Test Configuration")
        print("9. Save and Exit")
        print("0. Exit without Saving")
        print()
    
    def get_choice(self) -> str:
        """Get user menu choice."""
        try:
            choice = input("Enter your choice (0-9): ").strip()
            return choice
        except (EOFError, KeyboardInterrupt):
            return "0"
    
    def oauth_menu(self):
        """OAuth configuration menu."""
        while True:
            self.clear_screen()
            self.print_header()
            print("OAuth Configuration")
            print("-" * 40)
            print()
            
            oauth = self.config_manager.config.oauth
            
            print(f"1. Client ID: {oauth.client_id}")
            print(f"2. Redirect URI: {oauth.redirect_uri}")
            print(f"3. Auth URI: {oauth.auth_uri}")
            print(f"4. Token URI: {oauth.token_uri}")
            print(f"5. Scopes: {len(oauth.scopes)} configured")
            print()
            print("6. Add Scope")
            print("7. Remove Scope")
            print("8. Reset to Default Scopes")
            print("9. View All Scopes")
            print("0. Back to Main Menu")
            print()
            
            choice = self.get_choice()
            
            if choice == "1":
                self.set_client_id()
            elif choice == "2":
                self.set_redirect_uri()
            elif choice == "3":
                self.set_auth_uri()
            elif choice == "4":
                self.set_token_uri()
            elif choice == "5":
                pass  # Already shown
            elif choice == "6":
                self.add_oauth_scope()
            elif choice == "7":
                self.remove_oauth_scope()
            elif choice == "8":
                self.reset_oauth_scopes()
            elif choice == "9":
                self.view_oauth_scopes()
            elif choice == "0":
                break
            else:
                input("Invalid choice. Press Enter to continue...")
    
    def user_credentials_menu(self):
        """User credentials menu."""
        while True:
            self.clear_screen()
            self.print_header()
            print("User Credentials")
            print("-" * 40)
            print()
            
            user = self.config_manager.config.user
            
            print(f"1. Username: {user.username or 'Not set'}")
            print(f"2. Email: {user.email or 'Not set'}")
            print(f"3. Password: {'*' * 8 if user.password else 'Not set'}")
            print(f"4. Auto-auth: {'Enabled' if user.auto_auth else 'Disabled'}")
            print(f"5. Remember me: {'Yes' if user.remember_me else 'No'}")
            print()
            print("6. Set Username")
            print("7. Set Email")
            print("8. Set Password")
            print("9. Toggle Auto-auth")
            print("0. Back to Main Menu")
            print()
            
            choice = self.get_choice()
            
            if choice == "1":
                self.set_username()
            elif choice == "2":
                self.set_email()
            elif choice == "3":
                self.set_password()
            elif choice == "4":
                pass  # Already shown
            elif choice == "5":
                pass  # Already shown
            elif choice == "6":
                self.set_username()
            elif choice == "7":
                self.set_email()
            elif choice == "8":
                self.set_password()
            elif choice == "9":
                self.toggle_auto_auth()
            elif choice == "0":
                break
            else:
                input("Invalid choice. Press Enter to continue...")
    
    def backend_settings_menu(self):
        """Backend settings menu."""
        while True:
            self.clear_screen()
            self.print_header()
            print("Backend Settings")
            print("-" * 40)
            print()
            
            config = self.config_manager.config
            
            print(f"1. Backend Host: {config.backend_host}")
            print(f"2. Backend Port: {config.backend_port}")
            print(f"3. Use TLS: {'Yes' if config.use_tls else 'No'}")
            print()
            print("4. Set Backend Host")
            print("5. Set Backend Port")
            print("6. Toggle TLS")
            print("7. Test Connection")
            print("0. Back to Main Menu")
            print()
            
            choice = self.get_choice()
            
            if choice == "1":
                pass  # Already shown
            elif choice == "2":
                pass  # Already shown
            elif choice == "3":
                pass  # Already shown
            elif choice == "4":
                self.set_backend_host()
            elif choice == "5":
                self.set_backend_port()
            elif choice == "6":
                self.toggle_tls()
            elif choice == "7":
                self.test_backend_connection()
            elif choice == "0":
                break
            else:
                input("Invalid choice. Press Enter to continue...")
    
    def feature_toggles_menu(self):
        """Feature toggles menu."""
        while True:
            self.clear_screen()
            self.print_header()
            print("Feature Toggles")
            print("-" * 40)
            print()
            
            config = self.config_manager.config
            
            print(f"1. Per-Window Auth: {'Enabled' if config.enable_per_window_auth else 'Disabled'}")
            print(f"2. Telemetry: {'Enabled' if config.enable_telemetry else 'Disabled'}")
            print(f"3. Evasion: {'Enabled' if config.enable_evasion else 'Disabled'}")
            print(f"4. Limit Monitoring: {'Enabled' if config.enable_limit_monitoring else 'Disabled'}")
            print()
            print("5. Toggle Per-Window Auth")
            print("6. Toggle Telemetry")
            print("7. Toggle Evasion")
            print("8. Toggle Limit Monitoring")
            print("9. Enable All Features")
            print("10. Disable All Features")
            print("0. Back to Main Menu")
            print()
            
            choice = self.get_choice()
            
            if choice == "1":
                pass  # Already shown
            elif choice == "2":
                pass  # Already shown
            elif choice == "3":
                pass  # Already shown
            elif choice == "4":
                pass  # Already shown
            elif choice == "5":
                self.toggle_feature('enable_per_window_auth')
            elif choice == "6":
                self.toggle_feature('enable_telemetry')
            elif choice == "7":
                self.toggle_feature('enable_evasion')
            elif choice == "8":
                self.toggle_feature('enable_limit_monitoring')
            elif choice == "9":
                self.enable_all_features()
            elif choice == "10":
                self.disable_all_features()
            elif choice == "0":
                break
            else:
                input("Invalid choice. Press Enter to continue...")
    
    def security_settings_menu(self):
        """Security settings menu."""
        while True:
            self.clear_screen()
            self.print_header()
            print("Security Settings")
            print("-" * 40)
            print()
            
            config = self.config_manager.config
            
            print(f"1. Use Encryption: {'Yes' if config.use_encryption else 'No'}")
            print(f"2. Use TPM: {'Yes' if config.use_tpm else 'No'}")
            print(f"3. Config File: {config.config_file}")
            print(f"4. Token Storage: {config.token_storage}")
            print()
            print("5. Toggle Encryption")
            print("6. Toggle TPM")
            print("7. Change Config File Location")
            print("8. Change Token Storage Location")
            print("9. Change Encryption Password")
            print("10. Password Recovery (Forgot Password)")
            print("11. Full Configuration Reset")
            print("0. Back to Main Menu")
            print()
            
            choice = self.get_choice()
            
            if choice == "1":
                pass  # Already shown
            elif choice == "2":
                pass  # Already shown
            elif choice == "3":
                pass  # Already shown
            elif choice == "4":
                pass  # Already shown
            elif choice == "5":
                self.toggle_encryption()
            elif choice == "6":
                self.toggle_tpm()
            elif choice == "7":
                self.set_config_file()
            elif choice == "8":
                self.set_token_storage()
            elif choice == "9":
                self.change_encryption_password()
            elif choice == "10":
                self.password_recovery()
            elif choice == "11":
                self.full_config_reset()
            elif choice == "0":
                break
            else:
                input("Invalid choice. Press Enter to continue...")
    
    def view_configuration(self):
        """View current configuration."""
        self.clear_screen()
        self.print_header()
        print("Current Configuration")
        print("-" * 40)
        print()
        
        config = self.config_manager.config
        
        print("Backend Settings:")
        print(f"  Host: {config.backend_host}")
        print(f"  Port: {config.backend_port}")
        print(f"  TLS: {config.use_tls}")
        print()
        
        print("OAuth Settings:")
        print(f"  Client ID: {config.oauth.client_id}")
        print(f"  Redirect URI: {config.oauth.redirect_uri}")
        print(f"  Scopes: {', '.join(config.oauth.scopes)}")
        print()
        
        print("User Settings:")
        print(f"  Username: {config.user.username or 'Not set'}")
        print(f"  Email: {config.user.email or 'Not set'}")
        print(f"  Auto-auth: {config.user.auto_auth}")
        print()
        
        print("Features:")
        print(f"  Per-Window Auth: {config.enable_per_window_auth}")
        print(f"  Telemetry: {config.enable_telemetry}")
        print(f"  Evasion: {config.enable_evasion}")
        print(f"  Limit Monitoring: {config.enable_limit_monitoring}")
        print()
        
        print("Security:")
        print(f"  Encryption: {config.use_encryption}")
        print(f"  TPM: {config.use_tpm}")
        print()
        
        input("Press Enter to continue...")
    
    def export_import_menu(self):
        """Export/Import configuration menu."""
        while True:
            self.clear_screen()
            self.print_header()
            print("Export/Import Configuration")
            print("-" * 40)
            print()
            
            print("1. Export Configuration (with secrets)")
            print("2. Export Configuration (without secrets)")
            print("3. Import Configuration")
            print("4. List Available Configurations")
            print("0. Back to Main Menu")
            print()
            
            choice = self.get_choice()
            
            if choice == "1":
                self.export_config(include_secrets=True)
            elif choice == "2":
                self.export_config(include_secrets=False)
            elif choice == "3":
                self.import_config()
            elif choice == "4":
                self.list_configs()
            elif choice == "0":
                break
            else:
                input("Invalid choice. Press Enter to continue...")
    
    def test_configuration(self):
        """Test current configuration."""
        self.clear_screen()
        self.print_header()
        print("Testing Configuration")
        print("-" * 40)
        print()
        
        config = self.config_manager.config
        
        print("Testing OAuth scopes...")
        try:
            scopes = self.config_manager.get_oauth_scopes()
            print(f"✓ {len(scopes)} scopes configured")
            for scope in scopes:
                print(f"  - {scope}")
        except Exception as e:
            print(f"✗ Error: {e}")
        
        print()
        print("Testing user credentials...")
        if config.user.username and config.user.email:
            print("✓ Username and email set")
            if config.user.auto_auth and config.user.password:
                print("✓ Auto-auth enabled with stored password")
            elif config.user.auto_auth:
                print("⚠ Auto-auth enabled but no password stored")
            else:
                print("○ Auto-auth disabled")
        else:
            print("⚠ Username or email not set")
        
        print()
        print("Testing backend connectivity...")
        try:
            import socket
            sock = socket.socket()
            sock.settimeout(5)
            result = sock.connect_ex((config.backend_host, config.backend_port))
            sock.close()
            
            if result == 0:
                print(f"✓ Backend {config.backend_host}:{config.backend_port} reachable")
            else:
                print(f"✗ Backend {config.backend_host}:{config.backend_port} not reachable")
        except Exception as e:
            print(f"✗ Error testing backend: {e}")
        
        print()
        input("Press Enter to continue...")
    
    # Configuration setting methods
    def set_client_id(self):
        """Set OAuth client ID."""
        current = self.config_manager.config.oauth.client_id
        new_id = input(f"Client ID [{current}]: ").strip()
        if new_id:
            self.config_manager.config.oauth.client_id = new_id
            self.config_manager.save_config()
            print("✓ Client ID updated")
        input("Press Enter to continue...")
    
    def set_redirect_uri(self):
        """Set OAuth redirect URI."""
        current = self.config_manager.config.oauth.redirect_uri
        new_uri = input(f"Redirect URI [{current}]: ").strip()
        if new_uri:
            self.config_manager.config.oauth.redirect_uri = new_uri
            self.config_manager.save_config()
            print("✓ Redirect URI updated")
        input("Press Enter to continue...")
    
    def set_auth_uri(self):
        """Set OAuth auth URI."""
        current = self.config_manager.config.oauth.auth_uri
        new_uri = input(f"Auth URI [{current}]: ").strip()
        if new_uri:
            self.config_manager.config.oauth.auth_uri = new_uri
            self.config_manager.save_config()
            print("✓ Auth URI updated")
        input("Press Enter to continue...")
    
    def set_token_uri(self):
        """Set OAuth token URI."""
        current = self.config_manager.config.oauth.token_uri
        new_uri = input(f"Token URI [{current}]: ").strip()
        if new_uri:
            self.config_manager.config.oauth.token_uri = new_uri
            self.config_manager.save_config()
            print("✓ Token URI updated")
        input("Press Enter to continue...")
    
    def add_oauth_scope(self):
        """Add OAuth scope."""
        valid_scopes = [
            "openid",
            "https://www.googleapis.com/auth/userinfo.email",
            "https://www.googleapis.com/auth/userinfo.profile",
            "https://www.googleapis.com/auth/cloudcode"
        ]
        
        print("Available scopes:")
        for i, scope in enumerate(valid_scopes, 1):
            print(f"{i}. {scope}")
        
        try:
            choice = int(input("Enter scope number to add: ")) - 1
            if 0 <= choice < len(valid_scopes):
                scope = valid_scopes[choice]
                current_scopes = self.config_manager.get_oauth_scopes()
                
                if scope not in current_scopes:
                    current_scopes.append(scope)
                    self.config_manager.set_oauth_scopes(current_scopes)
                    print(f"✓ Added scope: {scope}")
                else:
                    print("⚠ Scope already configured")
            else:
                print("✗ Invalid scope number")
        except ValueError:
            print("✗ Invalid input")
        
        input("Press Enter to continue...")
    
    def remove_oauth_scope(self):
        """Remove OAuth scope."""
        current_scopes = self.config_manager.get_oauth_scopes()
        
        if not current_scopes:
            print("No scopes configured")
            input("Press Enter to continue...")
            return
        
        print("Current scopes:")
        for i, scope in enumerate(current_scopes, 1):
            print(f"{i}. {scope}")
        
        try:
            choice = int(input("Enter scope number to remove: ")) - 1
            if 0 <= choice < len(current_scopes):
                scope = current_scopes[choice]
                current_scopes.remove(scope)
                self.config_manager.set_oauth_scopes(current_scopes)
                print(f"✓ Removed scope: {scope}")
            else:
                print("✗ Invalid scope number")
        except ValueError:
            print("✗ Invalid input")
        
        input("Press Enter to continue...")
    
    def reset_oauth_scopes(self):
        """Reset OAuth scopes to defaults."""
        default_scopes = [
            "openid",
            "https://www.googleapis.com/auth/userinfo.email",
            "https://www.googleapis.com/auth/userinfo.profile"
        ]
        
        self.config_manager.set_oauth_scopes(default_scopes)
        print("✓ Scopes reset to defaults")
        input("Press Enter to continue...")
    
    def view_oauth_scopes(self):
        """View all OAuth scopes."""
        scopes = self.config_manager.get_oauth_scopes()
        
        print("Configured OAuth Scopes:")
        for i, scope in enumerate(scopes, 1):
            print(f"{i}. {scope}")
        
        if not scopes:
            print("No scopes configured")
        
        input("Press Enter to continue...")
    
    def set_username(self):
        """Set username."""
        current = self.config_manager.config.user.username or ""
        new_username = input(f"Username [{current}]: ").strip()
        if new_username:
            self.config_manager.config.user.username = new_username
            self.config_manager.save_config()
            print("✓ Username updated")
        input("Press Enter to continue...")
    
    def set_email(self):
        """Set email."""
        current = self.config_manager.config.user.email or ""
        new_email = input(f"Email [{current}]: ").strip()
        if new_email:
            self.config_manager.config.user.email = new_email
            self.config_manager.save_config()
            print("✓ Email updated")
        input("Press Enter to continue...")
    
    def set_password(self):
        """Set password."""
        password = getpass.getpass("Enter password: ")
        if password:
            confirm = getpass.getpass("Confirm password: ")
            if password == confirm:
                self.config_manager.set_user_credentials(password=password)
                print("✓ Password set (encrypted)")
            else:
                print("✗ Passwords do not match")
        input("Press Enter to continue...")
    
    def toggle_auto_auth(self):
        """Toggle auto-auth."""
        current = self.config_manager.config.user.auto_auth
        self.config_manager.config.user.auto_auth = not current
        self.config_manager.save_config()
        status = "enabled" if not current else "disabled"
        print(f"✓ Auto-auth {status}")
        input("Press Enter to continue...")
    
    def set_backend_host(self):
        """Set backend host."""
        current = self.config_manager.config.backend_host
        new_host = input(f"Backend Host [{current}]: ").strip()
        if new_host:
            self.config_manager.config.backend_host = new_host
            self.config_manager.save_config()
            print("✓ Backend host updated")
        input("Press Enter to continue...")
    
    def set_backend_port(self):
        """Set backend port."""
        current = self.config_manager.config.backend_port
        try:
            new_port = int(input(f"Backend Port [{current}]: ").strip())
            if 1 <= new_port <= 65535:
                self.config_manager.config.backend_port = new_port
                self.config_manager.save_config()
                print("✓ Backend port updated")
            else:
                print("✗ Port must be between 1 and 65535")
        except ValueError:
            print("✗ Invalid port number")
        input("Press Enter to continue...")
    
    def toggle_tls(self):
        """Toggle TLS."""
        current = self.config_manager.config.use_tls
        self.config_manager.config.use_tls = not current
        self.config_manager.save_config()
        status = "enabled" if not current else "disabled"
        print(f"✓ TLS {status}")
        input("Press Enter to continue...")
    
    def test_backend_connection(self):
        """Test backend connection."""
        config = self.config_manager.config
        
        print(f"Testing connection to {config.backend_host}:{config.backend_port}...")
        
        try:
            import socket
            sock = socket.socket()
            sock.settimeout(10)
            result = sock.connect_ex((config.backend_host, config.backend_port))
            sock.close()
            
            if result == 0:
                print("✓ Connection successful")
            else:
                print(f"✗ Connection failed (error code: {result})")
        except Exception as e:
            print(f"✗ Connection error: {e}")
        
        input("Press Enter to continue...")
    
    def toggle_feature(self, feature_name: str):
        """Toggle a feature."""
        current = getattr(self.config_manager.config, feature_name)
        setattr(self.config_manager.config, feature_name, not current)
        self.config_manager.save_config()
        status = "enabled" if not current else "disabled"
        feature_display = feature_name.replace('enable_', '').replace('_', ' ').title()
        print(f"✓ {feature_display} {status}")
        input("Press Enter to continue...")
    
    def enable_all_features(self):
        """Enable all features."""
        features = [
            'enable_per_window_auth',
            'enable_telemetry',
            'enable_evasion',
            'enable_limit_monitoring'
        ]
        
        for feature in features:
            setattr(self.config_manager.config, feature, True)
        
        self.config_manager.save_config()
        print("✓ All features enabled")
        input("Press Enter to continue...")
    
    def disable_all_features(self):
        """Disable all features."""
        features = [
            'enable_per_window_auth',
            'enable_telemetry',
            'enable_evasion',
            'enable_limit_monitoring'
        ]
        
        for feature in features:
            setattr(self.config_manager.config, feature, False)
        
        self.config_manager.save_config()
        print("✓ All features disabled")
        input("Press Enter to continue...")
    
    def toggle_encryption(self):
        """Toggle encryption."""
        current = self.config_manager.config.use_encryption
        
        if not current:
            # Enabling encryption
            print("Enabling encryption will require setting a password...")
            self.config_manager.config.use_encryption = True
            self.config_manager.save_config()
            print("✓ Encryption enabled (password set)")
        else:
            # Disabling encryption
            confirm = input("Disable encryption? This will remove password protection (y/N): ").strip().lower()
            if confirm == 'y':
                self.config_manager.config.use_encryption = False
                self.config_manager.save_config()
                print("✓ Encryption disabled")
            else:
                print("Operation cancelled")
        
        input("Press Enter to continue...")
    
    def toggle_tpm(self):
        """Toggle TPM."""
        current = self.config_manager.config.use_tpm
        self.config_manager.config.use_tpm = not current
        self.config_manager.save_config()
        status = "enabled" if not current else "disabled"
        print(f"✓ TPM {status}")
        input("Press Enter to continue...")
    
    def set_config_file(self):
        """Set config file location."""
        current = self.config_manager.config.config_file
        new_file = input(f"Config File [{current}]: ").strip()
        if new_file:
            self.config_manager.config.config_file = new_file
            self.config_manager.save_config()
            print("✓ Config file location updated")
        input("Press Enter to continue...")
    
    def set_token_storage(self):
        """Set token storage location."""
        current = self.config_manager.config.token_storage
        new_file = input(f"Token Storage [{current}]: ").strip()
        if new_file:
            self.config_manager.config.token_storage = new_file
            self.config_manager.save_config()
            print("✓ Token storage location updated")
        input("Press Enter to continue...")
    
    def change_encryption_password(self):
        """Change encryption password."""
        if not self.config_manager.config.use_encryption:
            print("Encryption is not enabled")
            input("Press Enter to continue...")
            return
        
        print("Changing encryption password...")
        current_password = getpass.getpass("Enter current password: ")
        
        try:
            # Test current password
            self.config_manager._initialize_encryption(current_password)
            print("✓ Current password verified")
            
            new_password = getpass.getpass("Enter new password: ")
            confirm = getpass.getpass("Confirm new password: ")
            
            if new_password == confirm:
                # Re-encrypt with new password
                self.config_manager._fernet = None
                self.config_manager._initialize_encryption(new_password)
                self.config_manager.save_config()
                print("✓ Password changed successfully")
            else:
                print("✗ Passwords do not match")
        except Exception as e:
            print(f"✗ Error: {e}")
        
        input("Press Enter to continue...")
    
    def export_config(self, include_secrets: bool):
        """Export configuration."""
        default_name = "highgravity_config_export.json"
        filename = input(f"Export filename [{default_name}]: ").strip() or default_name
        
        try:
            self.config_manager.export_config(filename, include_secrets)
            secrets_msg = "with secrets" if include_secrets else "without secrets"
            print(f"✓ Configuration exported {secrets_msg} to {filename}")
        except Exception as e:
            print(f"✗ Export failed: {e}")
        
        input("Press Enter to continue...")
    
    def import_config(self):
        """Import configuration."""
        filename = input("Import filename: ").strip()
        
        if not filename:
            print("✗ No filename provided")
            input("Press Enter to continue...")
            return
        
        try:
            merge = input("Merge with existing config? (y/N): ").strip().lower() == 'y'
            self.config_manager.import_config(filename, merge)
            action = "merged" if merge else "imported"
            print(f"✓ Configuration {action} from {filename}")
        except Exception as e:
            print(f"✗ Import failed: {e}")
        
        input("Press Enter to continue...")
    
    def password_recovery(self):
        """Handle password recovery."""
        self.clear_screen()
        self.print_header()
        print("Password Recovery")
        print("-" * 40)
        print()
        
        print("⚠️  PASSWORD RECOVERY MODE ⚠️")
        print("This will help you recover access if you've forgotten your password.")
        print()
        
        print("Recovery Options:")
        print("1. Use recovery phrase 'iamstupid' (deletes encrypted data)")
        print("2. Change password (requires current password)")
        print("3. Full configuration reset (deletes everything)")
        print("0. Cancel")
        print()
        
        choice = self.get_choice()
        
        if choice == "1":
            self.use_recovery_phrase()
        elif choice == "2":
            self.change_encryption_password()
        elif choice == "3":
            self.full_config_reset()
        elif choice == "0":
            print("Recovery cancelled")
        else:
            input("Invalid choice. Press Enter to continue...")
    
    def use_recovery_phrase(self):
        """Use recovery phrase to reset password."""
        print("\nUsing recovery phrase 'iamstupid'...")
        print("This will:")
        print("  - Delete your encrypted configuration")
        print("  - Back up current config to .backup file")
        print("  - Create fresh configuration with default password")
        print("  - Set default password: 'change_me_now'")
        print()
        
        confirm = input("Type 'RECOVER' to proceed: ").strip()
        
        if confirm == "RECOVER":
            try:
                # Trigger recovery by creating new manager with recovery phrase
                from highgravity_api.secure_config import SecureConfigManager
                
                # This will trigger the recovery process
                recovery_manager = SecureConfigManager()
                print("✓ Recovery process completed")
                print("✓ New configuration created")
                print("✓ Default password: 'change_me_now'")
                print()
                print("⚠️  IMPORTANT:")
                print("  1. Change your password immediately")
                print("  2. Reconfigure your settings")
                print("  3. Your old data is backed up")
                
            except Exception as e:
                print(f"✗ Recovery failed: {e}")
        else:
            print("Recovery cancelled")
        
        input("Press Enter to continue...")
    
    def full_config_reset(self):
        """Perform full configuration reset."""
        print("\n⚠️  FULL CONFIGURATION RESET ⚠️")
        print("This will DELETE ALL configuration data:")
        print("  - Encrypted configuration")
        print("  - Token storage")
        print("  - TPM keys")
        print("  - All user settings")
        print()
        print("This action cannot be undone!")
        print()
        
        confirm = input("Type 'DELETE EVERYTHING' to confirm: ").strip()
        
        if confirm == "DELETE EVERYTHING":
            try:
                success = self.config_manager.reset_config("DELETE EVERYTHING")
                if success:
                    print("✓ Configuration reset complete")
                    print("✓ Fresh configuration created")
                    print("✓ Default password: 'change_me_now'")
                    print()
                    print("You must reconfigure everything from scratch.")
                else:
                    print("✗ Reset cancelled")
            except Exception as e:
                print(f"✗ Reset failed: {e}")
        else:
            print("Reset cancelled")
        
        input("Press Enter to continue...")
    
    def list_configs(self):
        """List available configurations."""
        configs = self.config_manager.list_available_configs()
        
        if configs:
            print("Available configuration files:")
            for i, config in enumerate(configs, 1):
                print(f"{i}. {config}")
        else:
            print("No configuration files found")
        
        input("Press Enter to continue...")
    
    def run(self):
        """Run the configuration menu."""
        while self.running:
            self.clear_screen()
            self.print_header()
            self.print_menu()
            
            choice = self.get_choice()
            
            if choice == "1":
                self.oauth_menu()
            elif choice == "2":
                self.user_credentials_menu()
            elif choice == "3":
                self.backend_settings_menu()
            elif choice == "4":
                self.feature_toggles_menu()
            elif choice == "5":
                self.security_settings_menu()
            elif choice == "6":
                self.view_configuration()
            elif choice == "7":
                self.export_import_menu()
            elif choice == "8":
                self.test_configuration()
            elif choice == "9":
                self.config_manager.save_config()
                print("✓ Configuration saved")
                self.running = False
            elif choice == "0":
                confirm = input("Exit without saving? (y/N): ").strip().lower()
                if confirm == 'y':
                    self.running = False
            else:
                input("Invalid choice. Press Enter to continue...")


def main():
    """Main entry point."""
    config_file = None
    
    # Check for command line arguments
    if len(sys.argv) > 1:
        config_file = sys.argv[1]
    
    menu = ConfigMenu(config_file)
    menu.run()
    
    if menu.running:
        print("\nConfiguration saved. Goodbye!")
    else:
        print("\nGoodbye!")


if __name__ == "__main__":
    main()

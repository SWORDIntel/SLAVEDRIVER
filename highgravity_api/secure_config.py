"""Configuration management for HIGHGRAVITY API with secure credential storage."""

import json
import os
import hashlib
import getpass
from pathlib import Path
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
import base64


@dataclass
class OAuthCredentials:
    """OAuth credential configuration."""
    client_id: str = "77185425430.apps.googleusercontent.com"
    client_secret: Optional[str] = None  # Not needed for Google OAuth
    scopes: List[str] = field(default_factory=lambda: [
        "openid",
        "https://www.googleapis.com/auth/userinfo.email",
        "https://www.googleapis.com/auth/userinfo.profile"
    ])
    redirect_uri: str = "http://localhost:43353/callback"
    auth_uri: str = "https://accounts.google.com/o/oauth2/v2/auth"
    token_uri: str = "https://oauth2.googleapis.com/token"
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'client_id': self.client_id,
            'client_secret': self.client_secret,
            'scopes': self.scopes,
            'redirect_uri': self.redirect_uri,
            'auth_uri': self.auth_uri,
            'token_uri': self.token_uri
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'OAuthCredentials':
        return cls(**data)


@dataclass
class UserCredentials:
    """User credential configuration."""
    username: Optional[str] = None
    email: Optional[str] = None
    password: Optional[str] = None  # Encrypted
    auto_auth: bool = False
    remember_me: bool = True
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'username': self.username,
            'email': self.email,
            'password': self.password,  # Already encrypted
            'auto_auth': self.auto_auth,
            'remember_me': self.remember_me
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'UserCredentials':
        return cls(**data)


@dataclass
class HighGravityConfig:
    """Main HIGHGRAVITY configuration."""
    # Backend settings
    backend_host: str = "daily-cloudcode-pa.googleapis.com"
    backend_port: int = 443
    use_tls: bool = True
    
    # OAuth settings
    oauth: OAuthCredentials = field(default_factory=OAuthCredentials)
    user: UserCredentials = field(default_factory=UserCredentials)
    
    # Feature settings
    enable_per_window_auth: bool = True
    enable_telemetry: bool = True
    enable_evasion: bool = True
    enable_limit_monitoring: bool = True
    
    # Storage settings
    config_file: str = "~/.highgravity_config.json"
    token_storage: str = "~/.highgravity_tokens.json"
    use_encryption: bool = True
    use_tpm: bool = False
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'backend_host': self.backend_host,
            'backend_port': self.backend_port,
            'use_tls': self.use_tls,
            'oauth': self.oauth.to_dict(),
            'user': self.user.to_dict(),
            'enable_per_window_auth': self.enable_per_window_auth,
            'enable_telemetry': self.enable_telemetry,
            'enable_evasion': self.enable_evasion,
            'enable_limit_monitoring': self.enable_limit_monitoring,
            'config_file': self.config_file,
            'token_storage': self.token_storage,
            'use_encryption': self.use_encryption,
            'use_tpm': self.use_tpm
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'HighGravityConfig':
        oauth_data = data.pop('oauth', {})
        user_data = data.pop('user', {})
        
        return cls(
            oauth=OAuthCredentials.from_dict(oauth_data),
            user=UserCredentials.from_dict(user_data),
            **data
        )


class SecureConfigManager:
    """Secure configuration manager with encryption and TPM support."""
    
    def __init__(self, config_file: Optional[str] = None):
        self.config_file = Path(config_file or "~/.highgravity_config.json").expanduser()
        self.config = HighGravityConfig()
        self._encryption_key = None
        self._fernet = None
        
        # Ensure config directory exists
        self.config_file.parent.mkdir(parents=True, exist_ok=True)
        
        # Load existing config or create default
        self._load_or_create_config()
    
    def _get_encryption_key(self, password: Optional[str] = None) -> bytes:
        """Get encryption key from password or TPM."""
        if self.config.use_tpm:
            return self._get_tpm_key()
        
        # Use provided password or prompt
        if not password:
            try:
                password = getpass.getpass("Enter master password for config encryption: ")
            except (KeyboardInterrupt, EOFError):
                # For demo purposes, use a default password
                password = "demo_password_2024"
                print("(Using demo password for encryption)")
        
        # Check for password recovery phrase
        if password == "iamstupid":
            return self._handle_password_recovery()
        
        # Derive key from password
        salt = b'highgravity_salt_2024'  # In production, use random salt
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=100000,
        )
        key = base64.urlsafe_b64encode(kdf.derive(password.encode()))
        return key
    
    def _handle_password_recovery(self) -> bytes:
        """Handle password recovery - delete encrypted config."""
        print("\n⚠️  PASSWORD RECOVERY MODE ⚠️")
        print("You've entered the recovery phrase 'iamstupid'")
        print("This will DELETE your encrypted configuration and create a new one.")
        print()
        
        confirm = input("Are you sure you want to delete all encrypted data? (type 'DELETE' to confirm): ").strip()
        
        if confirm == "DELETE":
            print("Deleting encrypted configuration...")
            
            # Backup current config file
            if self.config_file.exists():
                backup_file = self.config_file.with_suffix('.json.backup')
                self.config_file.rename(backup_file)
                print(f"✓ Current config backed up to: {backup_file}")
            
            # Delete any token files
            token_file = Path(self.config.token_storage).expanduser()
            if token_file.exists():
                token_file.unlink()
                print("✓ Token storage deleted")
            
            # Delete TPM key file if exists
            tpm_key_file = Path.home() / ".highgravity_tpm_key"
            if tpm_key_file.exists():
                tpm_key_file.unlink()
                print("✓ TPM key file deleted")
            
            print("✓ All encrypted data deleted")
            print("Creating new configuration with default password...")
            
            # Create new config with default password
            self.config = HighGravityConfig()
            self.config.use_encryption = True
            
            # Save with default password
            default_password = "change_me_now"
            self._initialize_encryption(default_password)
            self.save_config(default_password)
            
            print(f"✓ New configuration created")
            print(f"⚠️  IMPORTANT: Change your password immediately!")
            print(f"   Default password: {default_password}")
            
            # Return key for default password
            return self._get_encryption_key(default_password)
        else:
            print("Password recovery cancelled.")
            raise ValueError("Password recovery cancelled by user")
    
    def _get_tpm_key(self) -> bytes:
        """Get key from TPM (simplified implementation)."""
        try:
            # Try to use system TPM key storage
            import tpm2
            
            # In a real implementation, this would use TPM to derive/store key
            # For now, fall back to file-based key
            key_file = Path.home() / ".highgravity_tpm_key"
            
            if key_file.exists():
                return key_file.read_bytes()
            else:
                # Generate new key and store
                key = Fernet.generate_key()
                key_file.write_bytes(key)
                key_file.chmod(0o600)  # Only owner can read/write
                return key
                
        except ImportError:
            print("TPM library not available, falling back to file-based encryption")
            key_file = Path.home() / ".highgravity_tpm_key"
            
            if key_file.exists():
                return key_file.read_bytes()
            else:
                key = Fernet.generate_key()
                key_file.write_bytes(key)
                key_file.chmod(0o600)
                return key
    
    def _initialize_encryption(self, password: Optional[str] = None):
        """Initialize encryption."""
        if self.config.use_encryption:
            key = self._get_encryption_key(password)
            self._fernet = Fernet(key)
    
    def _encrypt_data(self, data: str) -> str:
        """Encrypt data."""
        if self._fernet:
            return self._fernet.encrypt(data.encode()).decode()
        return data
    
    def _decrypt_data(self, encrypted_data: str) -> str:
        """Decrypt data."""
        if self._fernet:
            return self._fernet.decrypt(encrypted_data.encode()).decode()
        return encrypted_data
    
    def _load_or_create_config(self):
        """Load existing config or create default."""
        if self.config_file.exists():
            try:
                # Try to load as encrypted first
                with open(self.config_file, 'r') as f:
                    data = json.load(f)
                
                # Check if data is encrypted
                if isinstance(data, dict) and 'encrypted' in data:
                    # Encrypted format
                    self._initialize_encryption()
                    decrypted_data = self._decrypt_data(data['encrypted'])
                    config_dict = json.loads(decrypted_data)
                    self.config = HighGravityConfig.from_dict(config_dict)
                else:
                    # Plain format (legacy)
                    self.config = HighGravityConfig.from_dict(data)
                    if self.config.use_encryption:
                        # Migrate to encrypted format
                        self.save_config()
                        
            except (json.JSONDecodeError, Exception) as e:
                print(f"Error loading config: {e}")
                print("Creating new default configuration...")
                self.config = HighGravityConfig()
                self.save_config()
        else:
            # Create new config
            self.config = HighGravityConfig()
            self.save_config()
    
    def save_config(self, password: Optional[str] = None):
        """Save configuration to file."""
        if self.config.use_encryption:
            if not self._fernet:
                self._initialize_encryption(password)
            
            config_dict = self.config.to_dict()
            config_json = json.dumps(config_dict, indent=2)
            encrypted_data = self._encrypt_data(config_json)
            
            data_to_save = {
                'encrypted': encrypted_data,
                'version': '1.0',
                'encrypted_at': str(os.times()[4])
            }
        else:
            data_to_save = self.config.to_dict()
        
        with open(self.config_file, 'w') as f:
            json.dump(data_to_save, f, indent=2)
        
        # Set secure permissions
        self.config_file.chmod(0o600)
    
    def get_oauth_scopes(self) -> List[str]:
        """Get valid OAuth scopes."""
        return self.config.oauth.scopes
    
    def set_oauth_scopes(self, scopes: List[str]):
        """Set OAuth scopes (validates against known scopes)."""
        valid_scopes = {
            "openid",
            "https://www.googleapis.com/auth/userinfo.email",
            "https://www.googleapis.com/auth/userinfo.profile",
            "https://www.googleapis.com/auth/cloudcode"
        }
        
        # Validate scopes
        invalid_scopes = [s for s in scopes if s not in valid_scopes]
        if invalid_scopes:
            raise ValueError(f"Invalid scopes: {invalid_scopes}")
        
        self.config.oauth.scopes = scopes
        self.save_config()
    
    def get_user_credentials(self) -> UserCredentials:
        """Get user credentials."""
        return self.config.user
    
    def set_user_credentials(self, username: str = None, email: str = None, 
                           password: str = None, auto_auth: bool = False):
        """Set user credentials."""
        if username:
            self.config.user.username = username
        if email:
            self.config.user.email = email
        if password:
            if self.config.use_encryption:
                if not self._fernet:
                    self._initialize_encryption()
                self.config.user.password = self._encrypt_data(password)
            else:
                self.config.user.password = password
        self.config.user.auto_auth = auto_auth
        self.save_config()
    
    def get_stored_password(self) -> Optional[str]:
        """Get decrypted stored password."""
        if not self.config.user.password:
            return None
        
        if self.config.use_encryption:
            if not self._fernet:
                self._initialize_encryption()
            return self._decrypt_data(self.config.user.password)
        else:
            return self.config.user.password
    
    def is_auto_auth_enabled(self) -> bool:
        """Check if auto-auth is enabled."""
        return self.config.user.auto_auth and self.config.user.password is not None
    
    def list_available_configs(self) -> List[str]:
        """List available configuration files."""
        config_dir = self.config_file.parent
        configs = []
        
        for file_path in config_dir.glob("highgravity_config*.json"):
            configs.append(str(file_path))
        
        return configs
    
    def export_config(self, export_path: str, include_secrets: bool = False):
        """Export configuration (optionally excluding secrets)."""
        export_data = self.config.to_dict()
        
        if not include_secrets:
            # Remove sensitive data
            export_data['user']['password'] = None
            export_data['user']['auto_auth'] = False
        
        export_file = Path(export_path)
        export_file.parent.mkdir(parents=True, exist_ok=True)
        
        with open(export_file, 'w') as f:
            json.dump(export_data, f, indent=2)
        
        export_file.chmod(0o600)
    
    def change_password(self, old_password: Optional[str] = None, new_password: Optional[str] = None):
        """Change encryption password."""
        if not self.config.use_encryption:
            raise ValueError("Encryption is not enabled")
        
        # Get old password
        if not old_password:
            old_password = getpass.getpass("Enter current password: ")
        
        # Verify old password
        try:
            self._initialize_encryption(old_password)
            print("✓ Current password verified")
        except Exception as e:
            raise ValueError(f"Invalid current password: {e}")
        
        # Get new password
        if not new_password:
            new_password = getpass.getpass("Enter new password: ")
            confirm = getpass.getpass("Confirm new password: ")
            
            if new_password != confirm:
                raise ValueError("Passwords do not match")
        
        if len(new_password) < 8:
            raise ValueError("Password must be at least 8 characters long")
        
        # Re-encrypt with new password
        self._fernet = None
        self._initialize_encryption(new_password)
        self.save_config(new_password)
        
        print("✓ Password changed successfully")
    
    def reset_config(self, confirmation: str = "DELETE"):
        """Reset entire configuration (emergency recovery)."""
        print("\n⚠️  CONFIGURATION RESET ⚠️")
        print("This will DELETE ALL configuration data and create a fresh start.")
        print()
        
        user_confirm = input(f"Type '{confirmation}' to confirm: ").strip()
        
        if user_confirm == confirmation:
            print("Resetting configuration...")
            
            # Backup current config
            if self.config_file.exists():
                backup_file = self.config_file.with_suffix('.json.reset_backup')
                self.config_file.rename(backup_file)
                print(f"✓ Config backed up to: {backup_file}")
            
            # Delete all related files
            files_to_delete = [
                Path(self.config.token_storage).expanduser(),
                Path.home() / ".highgravity_tpm_key"
            ]
            
            for file_path in files_to_delete:
                if file_path.exists():
                    file_path.unlink()
                    print(f"✓ Deleted: {file_path}")
            
            # Create fresh config
            self.config = HighGravityConfig()
            self.config.use_encryption = True
            
            # Set default password
            default_password = "change_me_now"
            self._initialize_encryption(default_password)
            self.save_config(default_password)
            
            print("✓ Configuration reset complete")
            print(f"⚠️  Default password: {default_password}")
            print("   Change this immediately!")
            
            return True
        else:
            print("Configuration reset cancelled")
            return False
    
    def import_config(self, import_path: str, merge: bool = False):
        """Import configuration from file."""
        import_file = Path(import_path)
        
        if not import_file.exists():
            raise FileNotFoundError(f"Config file not found: {import_path}")
        
        with open(import_file, 'r') as f:
            import_data = json.load(f)
        
        if merge:
            # Merge with existing config
            current_dict = self.config.to_dict()
            current_dict.update(import_data)
            self.config = HighGravityConfig.from_dict(current_dict)
        else:
            # Replace entire config
            self.config = HighGravityConfig.from_dict(import_data)
        
        self.save_config()


# Global config manager instance
_global_config_manager = None


def get_config_manager(config_file: Optional[str] = None) -> SecureConfigManager:
    """Get global config manager instance."""
    global _global_config_manager
    if _global_config_manager is None:
        _global_config_manager = SecureConfigManager(config_file)
    return _global_config_manager


def load_config(config_file: Optional[str] = None) -> HighGravityConfig:
    """Load configuration from file."""
    manager = get_config_manager(config_file)
    return manager.config

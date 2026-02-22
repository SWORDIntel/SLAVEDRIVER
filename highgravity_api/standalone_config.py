"""Standalone configuration for HIGHGRAVITY API without Antigravity."""

import json
import os
from typing import Dict, Optional, Any
from dataclasses import dataclass, field
from pathlib import Path

from .config import EvasionConfig, TelemetryConfig, MonitorConfig


@dataclass
class OAuthConfig:
    """OAuth configuration for token acquisition."""
    client_id: str = "77185425430.apps.googleusercontent.com"
    client_secret: Optional[str] = None
    scopes: list = field(default_factory=lambda: [
        "openid",
        "email", 
        "profile",
        "https://www.googleapis.com/auth/cloudcode"
    ])
    redirect_uri: str = "http://localhost:8080/callback"
    auth_url: str = "https://accounts.google.com/o/oauth2/v2/auth"
    token_url: str = "https://oauth2.googleapis.com/token"
    token_file: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'client_id': self.client_id,
            'client_secret': self.client_secret,
            'scopes': self.scopes,
            'redirect_uri': self.redirect_uri,
            'auth_url': self.auth_url,
            'token_url': self.token_url,
            'token_file': self.token_file,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'OAuthConfig':
        return cls(**data)


@dataclass
class StandaloneConfig:
    """Configuration for standalone HIGHGRAVITY API."""
    
    # Basic connection settings
    backend_host: str = "daily-cloudcode-pa.googleapis.com"
    backend_port: int = 443
    use_tls: bool = True
    
    # Authentication
    oauth_token: Optional[str] = None  # ya29.* token
    csrf_token: Optional[str] = None
    auto_acquire_token: bool = True
    oauth: OAuthConfig = field(default_factory=OAuthConfig)
    
    # LSP emulation
    lsp_port: Optional[int] = None  # Auto-assign if None
    lsp_host: str = "127.0.0.1"
    
    # Feature toggles
    enable_routing_proof: bool = True
    enable_telemetry: bool = True
    enable_limit_monitoring: bool = True
    enable_evasion: bool = True
    
    # Subsystem configs
    evasion: EvasionConfig = field(default_factory=EvasionConfig)
    telemetry: TelemetryConfig = field(default_factory=TelemetryConfig)
    monitoring: MonitorConfig = field(default_factory=MonitorConfig)
    
    # Storage
    token_storage_file: Optional[str] = None
    config_file: Optional[str] = None
    
    def __post_init__(self):
        """Initialize defaults after creation."""
        if self.token_storage_file is None:
            # Default to ~/.highgravity_tokens.json
            home = Path.home()
            self.token_storage_file = str(home / ".highgravity_tokens.json")
        
        if self.oauth.token_file is None:
            self.oauth.token_file = self.token_storage_file
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            'backend_host': self.backend_host,
            'backend_port': self.backend_port,
            'use_tls': self.use_tls,
            'oauth_token': self.oauth_token,
            'csrf_token': self.csrf_token,
            'auto_acquire_token': self.auto_acquire_token,
            'oauth': self.oauth.to_dict(),
            'lsp_port': self.lsp_port,
            'lsp_host': self.lsp_host,
            'enable_routing_proof': self.enable_routing_proof,
            'enable_telemetry': self.enable_telemetry,
            'enable_limit_monitoring': self.enable_limit_monitoring,
            'enable_evasion': self.enable_evasion,
            'evasion': self.evasion.to_dict(),
            'telemetry': self.telemetry.to_dict(),
            'monitoring': self.monitoring.to_dict(),
            'token_storage_file': self.token_storage_file,
            'config_file': self.config_file,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'StandaloneConfig':
        """Create from dictionary."""
        # Handle nested configs
        if 'oauth' in data:
            data['oauth'] = OAuthConfig.from_dict(data['oauth'])
        if 'evasion' in data:
            data['evasion'] = EvasionConfig.from_dict(data['evasion'])
        if 'telemetry' in data:
            data['telemetry'] = TelemetryConfig.from_dict(data['telemetry'])
        if 'monitoring' in data:
            data['monitoring'] = MonitorConfig.from_dict(data['monitoring'])
        
        return cls(**data)
    
    def save(self, filepath: Optional[str] = None) -> None:
        """Save configuration to file."""
        if filepath is None:
            filepath = self.config_file or "standalone_config.json"
        
        with open(filepath, 'w') as f:
            json.dump(self.to_dict(), f, indent=2)
    
    @classmethod
    def load(cls, filepath: str) -> 'StandaloneConfig':
        """Load configuration from file."""
        with open(filepath, 'r') as f:
            data = json.load(f)
        
        config = cls.from_dict(data)
        config.config_file = filepath
        return config
    
    def get_backend_endpoint(self) -> str:
        """Get full backend endpoint URL."""
        scheme = "https" if self.use_tls else "http"
        return f"{scheme}://{self.backend_host}:{self.backend_port}"
    
    def has_valid_token(self) -> bool:
        """Check if a valid OAuth token is available."""
        return (
            self.oauth_token is not None and 
            isinstance(self.oauth_token, str) and
            self.oauth_token.startswith('ya29.') and
            len(self.oauth_token) > 100
        )
    
    def update_token(self, token: str) -> None:
        """Update OAuth token."""
        self.oauth_token = token
    
    def clear_token(self) -> None:
        """Clear stored OAuth token."""
        self.oauth_token = None
    
    def get_lsp_endpoint(self) -> str:
        """Get LSP endpoint for local emulation."""
        if self.lsp_port is None:
            # Auto-assign a port in the 40000-49999 range
            import socket
            sock = socket.socket()
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
            sock.close()
            self.lsp_port = port
        
        return f"{self.lsp_host}:{self.lsp_port}"
    
    def to_env_vars(self) -> Dict[str, str]:
        """Convert to environment variables."""
        return {
            'HIGHGRAVITY_BACKEND_HOST': self.backend_host,
            'HIGHGRAVITY_BACKEND_PORT': str(self.backend_port),
            'HIGHGRAVITY_OAUTH_TOKEN': self.oauth_token or '',
            'HIGHGRAVITY_CSRF_TOKEN': self.csrf_token or '',
            'HIGHGRAVITY_AUTO_ACQUIRE_TOKEN': str(self.auto_acquire_token),
            'HIGHGRAVITY_TOKEN_STORAGE': self.token_storage_file or '',
            'HIGHGRAVITY_LSP_PORT': str(self.lsp_port) if self.lsp_port else '',
        }
    
    @classmethod
    def from_env_vars(cls) -> 'StandaloneConfig':
        """Create from environment variables."""
        config = cls()
        
        config.backend_host = os.environ.get('HIGHGRAVITY_BACKEND_HOST', config.backend_host)
        config.backend_port = int(os.environ.get('HIGHGRAVITY_BACKEND_PORT', config.backend_port))
        config.oauth_token = os.environ.get('HIGHGRAVITY_OAUTH_TOKEN') or config.oauth_token
        config.csrf_token = os.environ.get('HIGHGRAVITY_CSRF_TOKEN') or config.csrf_token
        config.auto_acquire_token = os.environ.get('HIGHGRAVITY_AUTO_ACQUIRE_TOKEN', 'true').lower() == 'true'
        config.token_storage_file = os.environ.get('HIGHGRAVITY_TOKEN_STORAGE') or config.token_storage_file
        
        lsp_port = os.environ.get('HIGHGRAVITY_LSP_PORT')
        if lsp_port:
            config.lsp_port = int(lsp_port)
        
        return config

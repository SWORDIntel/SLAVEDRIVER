"""Test OAuth token manager."""

import pytest
import json
import time
import tempfile
import os
from unittest.mock import Mock, patch, MagicMock
from urllib.error import HTTPError

from highgravity_api.oauth_token_manager import (
    OAuthTokenManager, 
    TokenInfo,
    OAuthCallbackHandler
)
from highgravity_api.standalone_config import OAuthConfig


class TestTokenInfo:
    """Test TokenInfo class."""
    
    def test_token_creation(self):
        """Test token creation."""
        token = TokenInfo(
            access_token="ya29.test_token",
            expires_in=3600,
            refresh_token="refresh_123"
        )
        
        assert token.access_token == "ya29.test_token"
        assert token.token_type == "Bearer"
        assert token.expires_in == 3600
        assert token.refresh_token == "refresh_123"
        assert token.obtained_at > 0
        assert token.expires_at > token.obtained_at
    
    def test_token_expiration(self):
        """Test token expiration logic."""
        # Create expired token
        token = TokenInfo(
            access_token="ya29.test_token",
            expires_in=-3600,  # Expired 1 hour ago
            obtained_at=time.time() - 7200  # Obtained 2 hours ago
        )
        
        assert token.is_expired is True
        assert token.is_valid is False
        
        # Create valid token
        token = TokenInfo(
            access_token="ya29.test_token",
            expires_in=3600,
            obtained_at=time.time()
        )
        
        assert token.is_expired is False
        assert token.is_valid is True
    
    def test_token_validation(self):
        """Test token validation."""
        # Valid token
        token = TokenInfo(
            access_token="ya29.valid_token_123456789",
            expires_in=3600
        )
        assert token.is_valid is True
        
        # Invalid token (wrong prefix)
        token = TokenInfo(
            access_token="invalid_token",
            expires_in=3600
        )
        assert token.is_valid is False
        
        # Invalid token (too short)
        token = TokenInfo(
            access_token="ya29.short",
            expires_in=3600
        )
        assert token.is_valid is False
    
    def test_token_serialization(self):
        """Test token serialization."""
        token = TokenInfo(
            access_token="ya29.test_token",
            expires_in=3600,
            refresh_token="refresh_123",
            scope="openid email"
        )
        
        # To dict
        data = token.to_dict()
        assert isinstance(data, dict)
        assert data["access_token"] == "ya29.test_token"
        assert data["expires_in"] == 3600
        assert data["refresh_token"] == "refresh_123"
        assert data["scope"] == "openid email"
        
        # From dict
        loaded_token = TokenInfo.from_dict(data)
        assert loaded_token.access_token == token.access_token
        assert loaded_token.expires_in == token.expires_in
        assert loaded_token.refresh_token == token.refresh_token


class TestOAuthTokenManager:
    """Test OAuthTokenManager class."""
    
    def test_manager_creation(self, mock_oauth_config):
        """Test manager creation."""
        manager = OAuthTokenManager(mock_oauth_config)
        
        assert manager.config == mock_oauth_config
        assert manager._current_token is None
        assert manager._storage_file == mock_oauth_config.token_file
    
    def test_get_token_without_existing(self, mock_oauth_config):
        """Test getting token without existing token."""
        manager = OAuthTokenManager(mock_oauth_config)
        
        # Should return None when no token and no acquisition
        with patch.object(manager, '_acquire_new_token', return_value=False):
            token = manager.get_token()
            assert token is None
    
    def test_get_token_with_valid_existing(self, mock_oauth_config, mock_token_info):
        """Test getting token with valid existing token."""
        manager = OAuthTokenManager(mock_oauth_config)
        manager._current_token = mock_token_info
        
        token = manager.get_token()
        assert token == mock_token_info.access_token
    
    def test_get_token_with_expired_existing(self, mock_oauth_config, mock_token_info):
        """Test getting token with expired existing token."""
        # Create expired token
        expired_token = TokenInfo(
            access_token="ya29.expired",
            expires_in=-3600,
            refresh_token="refresh_123",
            obtained_at=time.time() - 7200
        )
        
        manager = OAuthTokenManager(mock_oauth_config)
        manager._current_token = expired_token
        
        # Should try to refresh
        with patch.object(manager, '_refresh_token', return_value=True):
            token = manager.get_token()
            assert token is not None
    
    def test_token_storage(self, mock_oauth_config, mock_token_info):
        """Test token storage to file."""
        manager = OAuthTokenManager(mock_oauth_config)
        manager._current_token = mock_token_info
        
        # Save token
        manager._save_token()
        
        # Verify file exists and contains token
        assert os.path.exists(mock_oauth_config.token_file)
        
        with open(mock_oauth_config.token_file, 'r') as f:
            data = json.load(f)
        
        assert data["access_token"] == mock_token_info.access_token
        assert data["expires_in"] == mock_token_info.expires_in
    
    def test_token_loading(self, mock_oauth_config, mock_token_info):
        """Test token loading from file."""
        # Save token to file
        with open(mock_oauth_config.token_file, 'w') as f:
            json.dump(mock_token_info.to_dict(), f)
        
        # Create manager and load token
        manager = OAuthTokenManager(mock_oauth_config)
        
        assert manager._current_token is not None
        assert manager._current_token.access_token == mock_token_info.access_token
    
    def test_token_revocation(self, mock_oauth_config, mock_token_info):
        """Test token revocation."""
        manager = OAuthTokenManager(mock_oauth_config)
        manager._current_token = mock_token_info
        
        # Mock successful revocation
        with patch('highgravity_api.oauth_token_manager.urlopen') as mock_urlopen:
            mock_response = Mock()
            mock_response.getcode.return_value = 200
            mock_urlopen.return_value.__enter__.return_value = mock_response
            
            result = manager.revoke_token()
            assert result is True
            assert manager._current_token is None
    
    def test_force_refresh(self, mock_oauth_config, mock_token_info):
        """Test force refresh."""
        manager = OAuthTokenManager(mock_oauth_config)
        manager._current_token = mock_token_info
        
        # Force refresh should ignore existing token
        with patch.object(manager, '_acquire_new_token', return_value=True) as mock_acquire:
            manager.get_token(force_refresh=True)
            mock_acquire.assert_called_once()


class TestOAuthFlow:
    """Test OAuth flow methods."""
    
    def test_start_callback_server(self, mock_oauth_config):
        """Test starting callback server."""
        manager = OAuthTokenManager(mock_oauth_config)
        
        with patch('highgravity_api.oauth_token_manager.http.server.HTTPServer') as mock_server:
            mock_server_instance = Mock()
            mock_server.return_value = mock_server_instance
            
            server = manager._start_callback_server()
            
            assert server is not None
            mock_server.assert_called_once()
    
    def test_exchange_code_for_token(self, mock_oauth_config):
        """Test exchanging code for token."""
        manager = OAuthTokenManager(mock_oauth_config)
        
        # Mock successful token exchange
        mock_response_data = {
            "access_token": "ya29.new_token",
            "token_type": "Bearer",
            "expires_in": 3600,
            "refresh_token": "new_refresh"
        }
        
        with patch('highgravity_api.oauth_token_manager.urlopen') as mock_urlopen:
            mock_response = Mock()
            mock_response.read.return_value.decode.return_value = json.dumps(mock_response_data)
            mock_urlopen.return_value.__enter__.return_value = mock_response
            
            result = manager._exchange_code_for_token("test_code", "test_verifier")
            
            assert result is True
            assert manager._current_token is not None
            assert manager._current_token.access_token == "ya29.new_token"
    
    def test_exchange_code_for_token_error(self, mock_oauth_config):
        """Test token exchange error handling."""
        manager = OAuthTokenManager(mock_oauth_config)
        
        with patch('highgravity_api.oauth_token_manager.urlopen') as mock_urlopen:
            mock_urlopen.side_effect = HTTPError("url", 400, "Bad Request", {}, None)
            
            result = manager._exchange_code_for_token("invalid_code", "verifier")
            
            assert result is False
            assert manager._current_token is None
    
    def test_refresh_token_success(self, mock_oauth_config):
        """Test successful token refresh."""
        manager = OAuthTokenManager(mock_oauth_config)
        
        # Set up token with refresh token
        manager._current_token = TokenInfo(
            access_token="ya29.old_token",
            refresh_token="refresh_123",
            expires_in=-3600  # Expired
        )
        
        # Mock successful refresh
        mock_response_data = {
            "access_token": "ya29.new_token",
            "expires_in": 3600,
            "refresh_token": "new_refresh"
        }
        
        with patch('highgravity_api.oauth_token_manager.urlopen') as mock_urlopen:
            mock_response = Mock()
            mock_response.read.return_value.decode.return_value = json.dumps(mock_response_data)
            mock_urlopen.return_value.__enter__.return_value = mock_response
            
            result = manager._refresh_token()
            
            assert result is True
            assert manager._current_token.access_token == "ya29.new_token"
    
    def test_refresh_token_no_refresh_token(self, mock_oauth_config):
        """Test refresh without refresh token."""
        manager = OAuthTokenManager(mock_oauth_config)
        
        # Set up token without refresh token
        manager._current_token = TokenInfo(
            access_token="ya29.old_token",
            expires_in=-3600  # Expired
        )
        
        result = manager._refresh_token()
        assert result is False


class TestOAuthCallbackHandler:
    """Test OAuth callback handler."""
    
    def test_callback_with_code(self):
        """Test callback with authorization code."""
        # Create mock server
        mock_server = Mock()
        handler = OAuthCallbackHandler()
        handler.server = mock_server
        
        # Mock request with code
        handler.path = "/callback?code=test_auth_code&state=test_state"
        handler.wfile = Mock()
        handler.send_response = Mock()
        handler.send_header = Mock()
        handler.end_headers = Mock()
        
        # Handle request
        handler.do_GET()
        
        # Verify code was extracted
        assert mock_server.auth_code == "test_auth_code"
        handler.send_response.assert_called_with(200)
    
    def test_callback_with_error(self):
        """Test callback with error."""
        mock_server = Mock()
        handler = OAuthCallbackHandler()
        handler.server = mock_server
        
        # Mock request with error
        handler.path = "/callback?error=access_denied"
        handler.wfile = Mock()
        handler.send_response = Mock()
        handler.send_header = Mock()
        handler.end_headers = Mock()
        
        # Handle request
        handler.do_GET()
        
        # Verify error was extracted
        assert mock_server.auth_error == "access_denied"
        handler.send_response.assert_called_with(400)
    
    def test_callback_invalid_path(self):
        """Test callback with invalid path."""
        handler = OAuthCallbackHandler()
        handler.wfile = Mock()
        handler.send_response = Mock()
        handler.end_headers = Mock()
        
        # Mock invalid request
        handler.path = "/invalid"
        
        # Handle request
        handler.do_GET()
        
        handler.send_response.assert_called_with(404)

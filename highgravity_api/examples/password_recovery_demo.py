"""Example of password recovery and configuration reset."""

import sys
import os
from pathlib import Path

# Add parent directory to path
parent_dir = Path(__file__).parent.parent
sys.path.insert(0, str(parent_dir))

from highgravity_api.secure_config import SecureConfigManager


def example_password_recovery():
    """Example of password recovery using 'iamstupid' phrase."""
    
    print("=== Password Recovery Example ===\n")
    
    # Create initial config with a password
    print("1. Creating initial configuration with password...")
    config_manager = SecureConfigManager()
    
    # Set some sensitive data
    config_manager.set_user_credentials(
        username="testuser",
        email="test@example.com",
        password="original_password123",
        auto_auth=True
    )
    
    print("✓ Configuration created with encrypted data")
    print(f"✓ Username: {config_manager.config.user.username}")
    print(f"✓ Password encrypted: {'*' * 8 if config_manager.config.user.password else 'None'}")
    print()
    
    # Simulate forgetting password
    print("2. Simulating forgotten password...")
    print("   User has forgotten the master password")
    print("   User enters 'iamstupid' as recovery phrase")
    print()
    
    # Create new config manager to simulate recovery
    try:
        recovery_manager = SecureConfigManager()
        # This would trigger the password recovery when user enters 'iamstupid'
        print("   Password recovery initiated...")
        print("   (In real usage, this would prompt for confirmation)")
    except Exception as e:
        print(f"   Recovery simulation: {e}")
    
    print()
    
    # Show what recovery would do
    print("3. What password recovery does:")
    print("   ✓ Backs up current encrypted config to .backup file")
    print("   ✓ Deletes token storage files")
    print("   ✓ Deletes TPM key files")
    print("   ✓ Creates fresh configuration with default password")
    print("   ✓ Sets default password: 'change_me_now'")
    print()
    
    print("4. After recovery:")
    print("   ✓ User can access configuration with default password")
    print("   ✓ All previous encrypted data is backed up")
    print("   ✓ User must reconfigure settings")
    print("   ✓ User should change password immediately")
    print()


def example_password_change():
    """Example of changing encryption password."""
    
    print("=== Password Change Example ===\n")
    
    # Create config with default password
    config_manager = SecureConfigManager()
    
    print("1. Current configuration:")
    print(f"   Encryption enabled: {config_manager.config.use_encryption}")
    print(f"   Username: {config_manager.config.user.username or 'Not set'}")
    print()
    
    # Change password
    print("2. Changing password...")
    try:
        # In real usage, this would prompt for passwords
        # For demo, we'll use direct method calls
        old_password = "demo_password_2024"
        new_password = "new_secure_password_123"
        
        config_manager.change_password(old_password, new_password)
        print("✓ Password changed successfully")
    except Exception as e:
        print(f"✗ Password change failed: {e}")
    
    print()
    
    # Test new password
    print("3. Testing new password...")
    try:
        # Create new manager to test new password
        test_manager = SecureConfigManager()
        print("✓ Configuration accessible with new password")
    except Exception as e:
        print(f"✗ Cannot access with new password: {e}")
    
    print()


def example_config_reset():
    """Example of full configuration reset."""
    
    print("=== Configuration Reset Example ===\n")
    
    # Create config with data
    config_manager = SecureConfigManager()
    
    # Add some data
    config_manager.set_user_credentials(
        username="reset_test_user",
        email="reset@example.com",
        password="reset_password123"
    )
    
    print("1. Configuration created with data:")
    print(f"   Username: {config_manager.config.user.username}")
    print(f"   Email: {config_manager.config.user.email}")
    print()
    
    # Show reset process
    print("2. Configuration reset process:")
    print("   ✓ Backs up current config to .reset_backup")
    print("   ✓ Deletes all encrypted data")
    print("   ✓ Deletes token storage")
    print("   ✓ Deletes TPM keys")
    print("   ✓ Creates fresh configuration")
    print("   ✓ Sets default password: 'change_me_now'")
    print()
    
    # Simulate reset (without actually doing it)
    print("3. Reset simulation:")
    print("   User would need to type 'DELETE' to confirm")
    print("   All data would be permanently deleted")
    print("   Fresh start with default settings")
    print()
    
    print("4. After reset:")
    print("   ✓ Clean configuration")
    print("   ✓ Default password: 'change_me_now'")
    print("   ✓ No user credentials stored")
    print("   ✓ No tokens stored")
    print("   ✓ Must reconfigure everything")
    print()


def example_security_best_practices():
    """Example of security best practices."""
    
    print("=== Security Best Practices ===\n")
    
    print("1. Password Management:")
    print("   ✓ Use strong passwords (8+ characters)")
    print("   ✓ Change password regularly")
    print("   ✓ Don't share passwords")
    print("   ✓ Use 'iamstupid' only for emergency recovery")
    print("   ✓ Change default password immediately after reset")
    print()
    
    print("2. Configuration Security:")
    print("   ✓ Enable encryption for sensitive data")
    print("   ✓ Use TPM if available for enhanced security")
    print("   ✓ Backup configurations regularly")
    print("   ✓ Store backups securely")
    print("   ✓ Delete old backups when no longer needed")
    print()
    
    print("3. Recovery Procedures:")
    print("   ✓ Keep recovery phrase 'iamstupid' confidential")
    print("   ✓ Understand recovery deletes data")
    print("   ✓ Have backup procedures in place")
    print("   ✓ Test recovery process in safe environment")
    print("   ✓ Document recovery steps for your team")
    print()
    
    print("4. OAuth Security:")
    print("   ✓ Use only valid OAuth scopes")
    print("   ✓ Don't request unnecessary permissions")
    print("   ✓ Rotate tokens regularly")
    print("   ✓ Revoke unused tokens")
    print("   ✓ Monitor token usage")
    print()
    
    print("5. File Security:")
    print("   ✓ Config files have secure permissions (600)")
    print("   ✓ Store in user home directory")
    print("   ✓ Don't commit to version control")
    print("   ✓ Encrypt sensitive exports")
    print("   ✓ Use secure deletion for old files")
    print()


def example_recovery_workflow():
    """Example of complete recovery workflow."""
    
    print("=== Complete Recovery Workflow ===\n")
    
    print("Scenario: User has forgotten master password")
    print()
    
    print("Step 1: Attempt normal access")
    print("   User tries to access configuration")
    print("   System prompts for master password")
    print("   User enters incorrect password multiple times")
    print("   Access denied")
    print()
    
    print("Step 2: Initiate recovery")
    print("   User enters 'iamstupid' as password")
    print("   System detects recovery phrase")
    print("   Warning message displayed")
    print("   User must type 'DELETE' to confirm")
    print()
    
    print("Step 3: Recovery process")
    print("   ✓ Current config backed up to .backup file")
    print("   ✓ Token storage files deleted")
    print("   ✓ TPM key files deleted")
    print("   ✓ New config created with default password")
    print("   ✓ Default password: 'change_me_now'")
    print()
    
    print("Step 4: Post-recovery actions")
    print("   ✓ User logs in with default password")
    print("   ✓ User changes password immediately")
    print("   ✓ User reconfigures OAuth settings")
    print("   ✓ User re-enters credentials")
    print("   ✓ User tests functionality")
    print()
    
    print("Step 5: Cleanup")
    print("   ✓ Verify backup is stored securely")
    print("   ✓ Delete backup if no longer needed")
    print("   ✓ Document the recovery incident")
    print("   ✓ Review security procedures")
    print()
    
    print("Alternative: Full Reset")
    print("   If recovery fails, use config.reset_config()")
    print("   Type 'DELETE' to confirm full reset")
    print("   This deletes everything and starts fresh")
    print()


if __name__ == "__main__":
    print("HIGHGRAVITY API - Password Recovery and Security Examples")
    print("=" * 65)
    print()
    
    # Run examples
    example_password_recovery()
    print("=" * 65)
    print()
    
    example_password_change()
    print("=" * 65)
    print()
    
    example_config_reset()
    print("=" * 65)
    print()
    
    example_security_best_practices()
    print("=" * 65)
    print()
    
    example_recovery_workflow()
    
    print("\n" + "=" * 65)
    print("Password Recovery Examples Complete!")
    print()
    print("Key Features:")
    print("✓ Emergency recovery with 'iamstupid' phrase")
    print("✓ Secure password change functionality")
    print("✓ Full configuration reset option")
    print("✓ Automatic backup before deletion")
    print("✓ Default password for recovery")
    print("✓ Security best practices guidance")
    print()
    print("Remember:")
    print("- Use 'iamstupid' only when you've forgotten your password")
    print("- This will delete your encrypted data")
    print("- Change the default password immediately after recovery")
    print("- Keep backups of important configurations")

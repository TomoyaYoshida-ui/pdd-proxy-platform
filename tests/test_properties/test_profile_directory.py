"""
Property-Based Tests for Profile Directory Manager

Feature: chrome-headed-crawler, Property 3: 平台配置目录唯一性
Feature: chrome-headed-crawler, Property 4: 配置目录位置正确性
Validates: Requirements 3.1, 3.5

Property 3: For any two different source platforms, their profile directory paths 
should be different, and each directory path should contain the corresponding 
platform identifier.

Property 4: For any source platform, its profile directory should be located under 
the user application data directory (%APPDATA%) in the PddProxyPlatform/browser_profiles 
subdirectory.
"""

from hypothesis import given, settings, strategies as st, assume
from datetime import timedelta
import os
import tempfile
from pathlib import Path
from itertools import combinations

from src.utils.profile_manager import ProfileDirectoryManager, ProfileInfo
from src.crawlers.base_crawler import SourcePlatform


# Feature: chrome-headed-crawler, Property 3: 平台配置目录唯一性
# Validates: Requirements 3.1
def test_profile_directory_uniqueness():
    """
    Property 3: 平台配置目录唯一性
    
    For any two different source platforms, their profile directory paths 
    should be different.
    """
    manager = ProfileDirectoryManager()
    
    # Get all platform directories
    platform_dirs = {platform: manager.get_profile_dir(platform) for platform in SourcePlatform}
    
    # Check all pairs of platforms have different directories
    for (p1, dir1), (p2, dir2) in combinations(platform_dirs.items(), 2):
        assert dir1 != dir2, f"Platforms {p1.value} and {p2.value} should have different directories"


# Feature: chrome-headed-crawler, Property 3: 平台配置目录唯一性
# Validates: Requirements 3.1
@given(platform=st.sampled_from(list(SourcePlatform)))
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_profile_directory_contains_platform_identifier(platform: SourcePlatform):
    """
    Property 3: 平台配置目录唯一性 (Platform Identifier)
    
    For any source platform, its profile directory path should contain 
    the platform identifier.
    """
    manager = ProfileDirectoryManager()
    profile_dir = manager.get_profile_dir(platform)
    
    # Directory path should contain the platform value
    assert platform.value in profile_dir, \
        f"Profile directory '{profile_dir}' should contain platform identifier '{platform.value}'"


# Feature: chrome-headed-crawler, Property 4: 配置目录位置正确性
# Validates: Requirements 3.5
@given(platform=st.sampled_from(list(SourcePlatform)))
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_profile_directory_location_correctness(platform: SourcePlatform):
    """
    Property 4: 配置目录位置正确性
    
    For any source platform, its profile directory should be located under 
    the PddProxyPlatform/browser_profiles subdirectory.
    """
    manager = ProfileDirectoryManager()
    profile_dir = manager.get_profile_dir(platform)
    
    # Directory should contain the expected subdirectory structure
    assert "PddProxyPlatform" in profile_dir, \
        f"Profile directory '{profile_dir}' should be under PddProxyPlatform"
    assert "browser_profiles" in profile_dir, \
        f"Profile directory '{profile_dir}' should be under browser_profiles"


# Feature: chrome-headed-crawler, Property 4: 配置目录位置正确性
# Validates: Requirements 3.5
def test_profile_directory_under_appdata():
    """
    Property 4: 配置目录位置正确性 (APPDATA Location)
    
    When APPDATA environment variable is set, profile directories should 
    be located under %APPDATA%/PddProxyPlatform/browser_profiles.
    """
    appdata = os.environ.get("APPDATA")
    if not appdata:
        # Skip if APPDATA is not set (non-Windows environment)
        return
    
    manager = ProfileDirectoryManager()
    
    for platform in SourcePlatform:
        profile_dir = manager.get_profile_dir(platform)
        
        # Normalize paths for comparison
        profile_path = Path(profile_dir).resolve()
        expected_base = Path(appdata) / "PddProxyPlatform" / "browser_profiles"
        
        # Profile directory should be under the expected base
        try:
            profile_path.relative_to(expected_base)
        except ValueError:
            assert False, \
                f"Profile directory '{profile_dir}' should be under '{expected_base}'"


# Feature: chrome-headed-crawler, Property 3: 平台配置目录唯一性
# Validates: Requirements 3.1
@given(platform=st.sampled_from(list(SourcePlatform)))
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_profile_directory_idempotent(platform: SourcePlatform):
    """
    Property 3: 平台配置目录唯一性 (Idempotence)
    
    For any platform, calling get_profile_dir multiple times should return 
    the same path (idempotent operation).
    """
    manager = ProfileDirectoryManager()
    
    dir1 = manager.get_profile_dir(platform)
    dir2 = manager.get_profile_dir(platform)
    
    assert dir1 == dir2, \
        f"get_profile_dir should be idempotent, got '{dir1}' and '{dir2}'"


# Feature: chrome-headed-crawler, Property 3 & 4: 配置目录功能测试
# Validates: Requirements 3.1, 3.5
@given(platform=st.sampled_from(list(SourcePlatform)))
@settings(max_examples=50, deadline=timedelta(seconds=10))
def test_ensure_profile_dir_creates_directory(platform: SourcePlatform):
    """
    Property 3 & 4: 配置目录功能测试 (Directory Creation)
    
    For any platform, ensure_profile_dir should create the directory if it 
    doesn't exist and return the correct path.
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        manager = ProfileDirectoryManager(base_dir=tmpdir)
        
        # Ensure directory is created
        profile_dir = manager.ensure_profile_dir(platform)
        
        # Directory should exist
        assert os.path.exists(profile_dir), \
            f"Profile directory '{profile_dir}' should exist after ensure_profile_dir"
        assert os.path.isdir(profile_dir), \
            f"Profile directory '{profile_dir}' should be a directory"
        
        # Path should contain platform identifier
        assert platform.value in profile_dir


# Feature: chrome-headed-crawler, Property 3: 平台配置目录唯一性
# Validates: Requirements 3.1
@given(platform=st.sampled_from(list(SourcePlatform)))
@settings(max_examples=50, deadline=timedelta(seconds=10))
def test_clear_profile_removes_directory(platform: SourcePlatform):
    """
    Property 3: 平台配置目录唯一性 (Directory Clearing)
    
    For any platform, clear_profile should remove the directory and return True.
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        manager = ProfileDirectoryManager(base_dir=tmpdir)
        
        # Create the directory first
        profile_dir = manager.ensure_profile_dir(platform)
        assert os.path.exists(profile_dir)
        
        # Clear the directory
        result = manager.clear_profile(platform)
        
        # Should return True and directory should not exist
        assert result is True, "clear_profile should return True"
        assert not os.path.exists(profile_dir), \
            f"Profile directory '{profile_dir}' should not exist after clear_profile"


# Feature: chrome-headed-crawler, Property 3: 平台配置目录唯一性
# Validates: Requirements 3.1
def test_list_profiles_returns_all_platforms():
    """
    Property 3: 平台配置目录唯一性 (List All Platforms)
    
    list_profiles should return information for all source platforms.
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        manager = ProfileDirectoryManager(base_dir=tmpdir)
        
        profiles = manager.list_profiles()
        
        # Should have an entry for each platform
        assert len(profiles) == len(SourcePlatform), \
            f"list_profiles should return {len(SourcePlatform)} entries"
        
        for platform in SourcePlatform:
            assert platform in profiles, \
                f"Platform {platform.value} should be in list_profiles result"
            
            info = profiles[platform]
            assert isinstance(info, ProfileInfo)
            assert info.platform == platform
            assert platform.value in info.path

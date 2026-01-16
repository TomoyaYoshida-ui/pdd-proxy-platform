"""
Property-Based Tests for Chrome Path Validation

Feature: chrome-headed-crawler, Property 1: Chrome 路径验证一致性
Validates: Requirements 1.3, 1.4

Property: For any file path string, the Chrome path validator should return 
consistent results: if the path points to a valid Chrome executable, it returns 
success; otherwise, it returns a failure result with an error message.
"""

from hypothesis import given, settings, strategies as st, assume
from datetime import timedelta
import os
import tempfile
from pathlib import Path

from src.utils.chrome_detector import ChromePathDetector, ChromeDetectionResult


# Strategy for generating random file paths
@st.composite
def random_path_strategy(draw):
    """生成随机路径字符串策略"""
    # Generate various path-like strings
    path_parts = draw(st.lists(
        st.text(
            min_size=1,
            max_size=20,
            alphabet=st.characters(
                whitelist_categories=("L", "N"),
                whitelist_characters="_-."
            )
        ).filter(lambda x: len(x.strip()) > 0),
        min_size=1,
        max_size=5
    ))
    
    # Build a path string
    if draw(st.booleans()):
        # Windows-style path
        drive = draw(st.sampled_from(["C:", "D:", "E:"]))
        return drive + "\\" + "\\".join(path_parts)
    else:
        # Unix-style path
        return "/" + "/".join(path_parts)


# Strategy for generating invalid paths (definitely not Chrome)
@st.composite
def invalid_path_strategy(draw):
    """生成无效路径策略"""
    strategies = [
        # Empty or whitespace
        st.just(""),
        st.text(alphabet=" \t\n", min_size=1, max_size=10),
        # Random non-existent paths
        random_path_strategy(),
        # Paths that don't end with chrome.exe
        st.text(min_size=1, max_size=50).map(lambda x: f"C:\\{x}\\notepad.exe"),
        st.text(min_size=1, max_size=50).map(lambda x: f"C:\\{x}\\firefox.exe"),
    ]
    return draw(st.one_of(strategies))


# Feature: chrome-headed-crawler, Property 1: Chrome 路径验证一致性
# Validates: Requirements 1.3, 1.4
@given(path=invalid_path_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_chrome_path_validation_consistency_invalid_paths(path):
    """
    Property 1: Chrome 路径验证一致性 (Invalid Paths)
    
    For any invalid path (empty, non-existent, or not chrome.exe),
    the validator should return found=False with an error message.
    """
    detector = ChromePathDetector()
    result = detector.validate(path)
    
    # Result should be a ChromeDetectionResult
    assert isinstance(result, ChromeDetectionResult)
    
    # For invalid paths, found should be False
    assert result.found is False, f"Invalid path '{path}' should not be found"
    
    # Error message should be present for invalid paths
    assert result.error is not None, f"Invalid path '{path}' should have an error message"
    assert len(result.error) > 0, "Error message should not be empty"


@given(path=random_path_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_chrome_path_validation_result_structure(path):
    """
    Property 1: Chrome 路径验证一致性 (Result Structure)
    
    For any path string, the validation result should have a consistent structure:
    - found is a boolean
    - If found is True, path and version should be set, error should be None
    - If found is False, error should be set
    """
    detector = ChromePathDetector()
    result = detector.validate(path)
    
    # Result should be a ChromeDetectionResult
    assert isinstance(result, ChromeDetectionResult)
    
    # found should be a boolean
    assert isinstance(result.found, bool)
    
    if result.found:
        # If found, path should be set and error should be None
        assert result.path is not None
        assert result.version is not None
        assert result.error is None
    else:
        # If not found, error should be set
        assert result.error is not None
        assert len(result.error) > 0


@given(path=st.text(min_size=0, max_size=100))
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_chrome_path_validation_idempotent(path):
    """
    Property 1: Chrome 路径验证一致性 (Idempotence)
    
    For any path string, calling validate multiple times should return
    the same result (idempotent operation).
    """
    detector = ChromePathDetector()
    
    result1 = detector.validate(path)
    result2 = detector.validate(path)
    
    # Results should be identical
    assert result1.found == result2.found
    assert result1.path == result2.path
    assert result1.version == result2.version
    assert result1.error == result2.error


@given(data=st.data())
@settings(max_examples=50, deadline=timedelta(seconds=10))
def test_chrome_path_empty_path_returns_error(data):
    """
    Property 1: Chrome 路径验证一致性 (Empty Path)
    
    Empty or None-like paths should always return found=False with an error.
    """
    detector = ChromePathDetector()
    
    # Test empty string
    result = detector.validate("")
    assert result.found is False
    assert result.error is not None
    assert "空" in result.error or "empty" in result.error.lower() or "不能为空" in result.error


@given(filename=st.text(min_size=1, max_size=20, alphabet="abcdefghijklmnopqrstuvwxyz"))
@settings(max_examples=50, deadline=timedelta(seconds=10))
def test_chrome_path_non_chrome_exe_returns_error(filename):
    """
    Property 1: Chrome 路径验证一致性 (Non-Chrome Executable)
    
    Paths that don't end with chrome.exe should return found=False.
    """
    assume(filename.lower() != "chrome")
    
    detector = ChromePathDetector()
    
    # Create a temporary file with a non-chrome name
    with tempfile.TemporaryDirectory() as tmpdir:
        fake_exe = Path(tmpdir) / f"{filename}.exe"
        fake_exe.write_text("fake")
        
        result = detector.validate(str(fake_exe))
        
        assert result.found is False
        assert result.error is not None
        assert "chrome.exe" in result.error.lower()

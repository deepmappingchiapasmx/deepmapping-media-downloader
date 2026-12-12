from __future__ import annotations

import pytest

from deep_media_downloader.core.errors import URLValidationError
from deep_media_downloader.core.security import (
    is_private_host,
    redact_url,
    validate_output_dir,
    validate_url,
)


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/video.mp4",
        "http://example.com",
        "https://example.com/ruta/ñandú?token=abc%20123",
        "https://sub.example.com:8443/a/b/c.m3u8?x=1#fragmento",
    ],
)
def test_validate_url_accepts_http_and_https(url: str) -> None:
    normalized = validate_url(url)
    assert normalized.startswith(("http://", "https://"))


def test_validate_url_adds_root_path() -> None:
    assert validate_url("https://example.com") == "https://example.com/"


@pytest.mark.parametrize(
    "url",
    [
        "",
        "   ",
        "file:///C:/Windows/System32/calc.exe",
        "ftp://example.com/file.mp4",
        "javascript:alert(1)",
        "data:text/html,hola",
        "//example.com/video.mp4",
        "https://user:password@example.com/video.mp4",
        "https://example.com/video con espacios.mp4",
        "https:///sin-host",
        "https://example.com:99999/video.mp4",
        "https://example.com/\x00video.mp4",
    ],
)
def test_validate_url_rejects_unsafe_or_invalid(url: str) -> None:
    with pytest.raises(URLValidationError):
        validate_url(url)


def test_validate_url_rejects_too_long() -> None:
    with pytest.raises(URLValidationError, match="demasiado larga"):
        validate_url("https://example.com/" + "a" * 9000)


def test_private_hosts_can_be_blocked() -> None:
    assert is_private_host("localhost")
    assert is_private_host("127.0.0.1")
    assert is_private_host("192.168.1.10")
    assert is_private_host("::1")
    assert not is_private_host("example.com")
    with pytest.raises(URLValidationError, match="locales o privadas"):
        validate_url("http://127.0.0.1:8080/video.mp4", allow_private=False)
    assert validate_url("http://127.0.0.1:8080/video.mp4", allow_private=True)


def test_redact_url_removes_credentials_query_and_fragment() -> None:
    safe = redact_url("https://user:secret@example.com/video.mp4?token=secreto#t=10")
    assert "user" not in safe
    assert "secret" not in safe
    assert "token" not in safe
    assert "secreto" not in safe
    assert safe == "https://example.com/video.mp4"


def test_validate_output_dir(tmp_path) -> None:
    assert validate_output_dir(str(tmp_path)) == str(tmp_path.resolve())
    with pytest.raises(ValueError):
        validate_output_dir("")
    with pytest.raises(ValueError):
        validate_output_dir("relative/path")
    with pytest.raises(ValueError):
        validate_output_dir(str(tmp_path / "no-existe"))

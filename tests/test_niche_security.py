import pytest

from automatizacion_content.niches.security import URLValidationError, validate_url


async def test_rejects_http_scheme():
    with pytest.raises(URLValidationError, match="scheme"):
        await validate_url("http://example.com")


async def test_rejects_file_scheme():
    with pytest.raises(URLValidationError, match="scheme"):
        await validate_url("file:///etc/passwd")


async def test_rejects_data_scheme():
    with pytest.raises(URLValidationError, match="scheme"):
        await validate_url("data:text/plain;base64,aGVsbG8=")


async def test_rejects_localhost_hostname():
    # localhost resolves to 127.0.0.1 — should fail IP filter regardless of scheme.
    with pytest.raises(URLValidationError, match="loopback|disallowed"):
        await validate_url("https://localhost")


async def test_rejects_raw_ipv4_literal():
    with pytest.raises(URLValidationError, match="ip literal"):
        await validate_url("https://192.0.2.1")


async def test_rejects_raw_ipv6_literal():
    with pytest.raises(URLValidationError, match="ip literal"):
        await validate_url("https://[::1]")


async def test_rejects_empty_url():
    with pytest.raises(URLValidationError):
        await validate_url("")


async def test_rejects_url_too_long():
    long_path = "a" * 2100
    with pytest.raises(URLValidationError, match="exceeds"):
        await validate_url(f"https://example.com/{long_path}")


async def test_accepts_valid_public_https():
    # example.com resolves to a public IP. Should pass.
    await validate_url("https://example.com/anything")

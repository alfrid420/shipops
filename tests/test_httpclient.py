"""Proxy-URL helper: percent-encoding makes the VM's egress proxy
parseable by httpx, and the raw password never appears in the output."""
import httpx

from app.httpclient import get_proxy_url


def test_no_proxy_env_returns_none(monkeypatch):
    monkeypatch.delenv("https_proxy", raising=False)
    monkeypatch.delenv("HTTPS_PROXY", raising=False)
    assert get_proxy_url() is None


def test_special_chars_in_credentials_are_encoded(monkeypatch):
    # A password containing @ and : — characters that break naive
    # proxy-URL splitting and httpx's strict parser.
    monkeypatch.setenv("https_proxy", "http://user:p@ss:word@proxy.example:3128")
    url = get_proxy_url()
    assert url is not None
    parsed = httpx.URL(url)  # must not raise
    assert parsed.host == "proxy.example"
    assert parsed.port == 3128
    # The raw credential must not appear verbatim in the rebuilt URL.
    assert "p@ss:word" not in url


def test_unparseable_proxy_env_falls_back_to_none(monkeypatch):
    # A credential character urlsplit rejects must not crash the helper.
    monkeypatch.setenv("https_proxy", "http://user:p]ss@proxy.example:3128")
    assert get_proxy_url() is None


def test_plain_proxy_passes_through(monkeypatch):
    monkeypatch.setenv("https_proxy", "http://user:pass@proxy.example:8080")
    url = get_proxy_url()
    assert httpx.URL(url).host == "proxy.example"
    assert httpx.URL(url).port == 8080

"""HTTP client helper for outbound calls.

The dev VM routes egress through an authenticated proxy whose env-var
credentials contain characters httpx's strict URL parser rejects
(it fails with "Invalid port"). This rebuilds the proxy URL with
percent-encoded userinfo. On hosts without a proxy configured
(e.g. Render) it returns a direct client.

The proxy URL (which contains credentials) is only ever held in
memory here — never logged or returned by the API.
"""
import os
from urllib.parse import quote, urlsplit

import httpx

# The dev VM's egress proxy intercepts TLS with its own CA, which is in
# the system bundle but NOT in httpx's bundled certifi store. Use the
# system bundle when it exists; otherwise fall back to httpx's default.
_CA_BUNDLE = "/etc/ssl/certs/ca-certificates.crt"


def get_proxy_url():
    """Proxy URL safe for httpx, or None when no proxy is configured."""
    raw = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY") or ""
    if not raw:
        return None
    try:
        parts = urlsplit(raw)
    except ValueError:
        # Unparseable proxy env (e.g. a credential character urlsplit
        # rejects) — fall back to a direct connection attempt rather
        # than crashing every outbound call.
        return None
    if not parts.hostname:
        return None
    auth = ""
    if parts.username:
        auth = quote(parts.username, safe="") + ":" + quote(parts.password or "", safe="") + "@"
    port = parts.port or 3128
    return f"{parts.scheme or 'http'}://{auth}{parts.hostname}:{port}"


def make_client(timeout: float = 10.0) -> httpx.Client:
    """An httpx client that works both on the proxied dev VM and on Render."""
    verify = _CA_BUNDLE if os.path.exists(_CA_BUNDLE) else True
    return httpx.Client(timeout=timeout, proxy=get_proxy_url(), trust_env=False, verify=verify)

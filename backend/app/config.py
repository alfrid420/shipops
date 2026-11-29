"""ShipOps settings.

DATABASE_URL defaults to a local SQLite file. Set it to a Postgres URL
to switch databases — no code change needed.
"""
import hashlib
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

DATABASE_URL = os.environ.get(
    "DATABASE_URL", f"sqlite:///{BASE_DIR / 'shipops.db'}"
)

# JWT secret — set SHIPOPS_SECRET_KEY in production. The dev default is
# only for local use; never ship a real deployment with it.
SECRET_KEY = os.environ.get("SHIPOPS_SECRET_KEY", "dev-only-secret-change-me")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60  # short-lived access tokens

# Health-check loop interval (seconds). Render's free tier sleeps when
# idle, so checks only run while the instance is awake — documented.
CHECK_INTERVAL_SECONDS = int(os.environ.get("SHIPOPS_CHECK_INTERVAL_SECONDS", "60"))
CHECK_TIMEOUT_SECONDS = 10.0
# Consecutive failed checks before an incident opens.
INCIDENT_FAILURE_THRESHOLD = 2
# How many health-check rows to keep per service.
HEALTH_HISTORY_KEEP = 500
# GitHub API: unauthenticated limit is 60 requests/hour, so refetch
# commits at most this often unless a manual sync is requested.
GITHUB_SYNC_MIN_INTERVAL_SECONDS = 900

# Fernet key for config-var values at rest. Derived from the JWT secret
# when SHIPOPS_FERNET_KEY is not set explicitly.
FERNET_KEY = os.environ.get("SHIPOPS_FERNET_KEY")
if not FERNET_KEY:
    digest = hashlib.sha256(f"shipops-fernet:{SECRET_KEY}".encode()).digest()
    import base64

    FERNET_KEY = base64.urlsafe_b64encode(digest).decode()

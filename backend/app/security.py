"""Security: current-user dependency, role checks, secret handling.

Secrets: config-var values are Fernet-encrypted at rest. The API only
ever returns a masked preview — the full value is never sent to a
browser and never written to a log.
"""
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from cryptography.fernet import Fernet

from .auth import decode_token
from .config import FERNET_KEY
from .database import get_db
from .models import User

_bearer = HTTPBearer(auto_error=False)
_fernet = Fernet(FERNET_KEY.encode())


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    if not credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not signed in")
    payload = decode_token(credentials.credentials)
    if not payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")
    user = db.query(User).filter(User.id == int(payload["sub"])).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user


def require_role(*roles: str):
    """Dependency factory: only users whose role is in `roles` may proceed."""

    def _check(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires role: {' or '.join(roles)} (you are {user.role})",
            )
        return user

    return _check


def encrypt_value(plain: str) -> str:
    return _fernet.encrypt(plain.encode()).decode()


def decrypt_value(enc: str) -> str:
    return _fernet.decrypt(enc.encode()).decode()


def mask_value(plain: str) -> str:
    """Masked preview for display. Never returns the full value."""
    if len(plain) <= 4:
        return "•" * len(plain)
    return f"{plain[:2]}{'•' * 6}{plain[-2:]}"

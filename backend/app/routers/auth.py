"""Auth router: sign-in (with a simple failed-attempt limit) + whoami."""
import time
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..auth import create_access_token, verify_password
from ..database import get_db
from ..models import User
from ..schemas import LoginRequest, TokenResponse, UserOut
from ..security import get_current_user
from ..serializers import user_out

router = APIRouter(prefix="/api/auth", tags=["auth"])

# In-memory failed sign-in tracking: 5 failures per email in 15 minutes
# locks that email out briefly. (Resets on restart — fine for a demo;
# the point is to show the control exists and is tested.)
_MAX_FAILURES = 5
_WINDOW_SECONDS = 900
_attempts = defaultdict(list)  # email -> [timestamps of failures]


def _locked_out(email: str) -> bool:
    now = time.time()
    recent = [t for t in _attempts[email] if now - t < _WINDOW_SECONDS]
    _attempts[email] = recent
    return len(recent) >= _MAX_FAILURES


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    if _locked_out(email):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed sign-in attempts — try again in 15 minutes",
        )
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(body.password, user.password_hash):
        _attempts[email].append(time.time())
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    _attempts.pop(email, None)
    token = create_access_token(user.id, user.role)
    return {"access_token": token, "token_type": "bearer", "user": user_out(user)}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user_out(user)

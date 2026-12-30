from datetime import datetime, timedelta, timezone
import secrets

import bcrypt
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from config import SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_HOURS
from database import User, AccountVersion, get_db

security = HTTPBearer(auto_error=False)


def validate_password(password: str):
    # bcrypt operates on bytes. Reject oversized input consistently across versions.
    if len(password.strip()) < 10 or len(password.encode()) > 72:
        raise ValueError("Use at least 10 characters and at most 72 UTF-8 bytes.")
    return password


def hash_password(password: str) -> str:
    return bcrypt.hashpw(validate_password(password).encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return len(password.encode()) <= 72 and bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:
        return False


def invalidate_sessions(db, user):
    db.merge(AccountVersion(username=user.username, stamp=secrets.token_hex(16)))


def create_access_token(db, user: User) -> str:
    version = db.get(AccountVersion, user.username)
    if version is None:
        invalidate_sessions(db, user)
        db.commit()
        version = db.get(AccountVersion, user.username)
    return jwt.encode({
        "sub": user.username, "uid": user.id, "ver": version.stamp,
        "exp": datetime.now(timezone.utc) + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS),
    }, SECRET_KEY, algorithm=ALGORITHM)


def validate_session(db, username, uid, stamp):
    user = db.get(User, uid, populate_existing=True)
    version = db.get(AccountVersion, username, populate_existing=True)
    if (not user or user.username != username or not user.is_active
            or not version or version.stamp != stamp):
        raise HTTPException(401, "Account or access changed. Sign in again.")
    return user


def get_current_user(
    creds: HTTPAuthorizationCredentials = Depends(security), db: Session = Depends(get_db)
) -> User:
    try:
        if not creds:
            raise jwt.InvalidTokenError()
        payload = jwt.decode(creds.credentials, SECRET_KEY, algorithms=[ALGORITHM],
                             options={"require": ["exp", "sub", "uid", "ver"]})
    except jwt.PyJWTError:
        raise HTTPException(401, "Session expired or invalid. Sign in again.")
    user = validate_session(db, payload["sub"], payload["uid"], payload["ver"])
    user.session_stamp = payload["ver"]
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Admin access required")
    return user

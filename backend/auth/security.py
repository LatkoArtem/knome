"""Access tokens (JWT), the signing key and password hashing."""
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import bcrypt
import jwt

from auth.db import DB_PATH

IS_PRODUCTION = os.getenv("ENV") == "production"
ACCESS_TTL = timedelta(minutes=15)
_ALGORITHM = "HS256"


def _load_secret() -> str:
    """JWT_SECRET, or in development a random key kept next to the database, outside git."""
    if secret := os.getenv("JWT_SECRET"):
        return secret
    if IS_PRODUCTION:
        raise RuntimeError("JWT_SECRET is required when ENV=production")
    path = Path(DB_PATH).with_name("jwt_secret")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_hex(32))
    return path.read_text().strip()


_SECRET = _load_secret()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode()[:72], bcrypt.gensalt()).decode()  # bcrypt reads 72 bytes at most


def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode()[:72], hashed.encode())


def create_access_token(user_id: str) -> str:
    payload = {"sub": user_id, "exp": datetime.now(timezone.utc) + ACCESS_TTL}
    return jwt.encode(payload, _SECRET, algorithm=_ALGORITHM)


def decode_token(token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, _SECRET, algorithms=[_ALGORITHM], options={"require": ["sub", "exp"]})
    except jwt.InvalidTokenError:
        return None

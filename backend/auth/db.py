"""SQLite store for sign-in: credentials, refresh tokens and bank tokens. Everything else lives in Kuzu."""
import sqlite3
import os
import time
from pathlib import Path
from typing import Optional

DB_PATH = os.getenv("AUTH_DB_PATH") or "./data/auth.db"
_conn: sqlite3.Connection | None = None


def _get_conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.execute("""
            CREATE TABLE IF NOT EXISTS auth_users (
                user_id     TEXT PRIMARY KEY,
                email       TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at  TEXT NOT NULL
            )
        """)
        _conn.execute("""
            CREATE TABLE IF NOT EXISTS user_integrations (
                user_id     TEXT NOT NULL,
                provider    TEXT NOT NULL,
                token       TEXT NOT NULL,
                meta        TEXT DEFAULT '{}',
                updated_at  TEXT NOT NULL,
                PRIMARY KEY (user_id, provider)
            )
        """)
        _conn.execute("""
            CREATE TABLE IF NOT EXISTS refresh_tokens (
                token_hash  TEXT PRIMARY KEY,
                user_id     TEXT NOT NULL,
                family      TEXT NOT NULL,
                expires_at  REAL NOT NULL,
                used_at     REAL
            )
        """)
        _conn.commit()
    return _conn


def create_auth_user(user_id: str, email: str, password_hash: str, created_at: str) -> None:
    db = _get_conn()
    db.execute(
        "INSERT INTO auth_users (user_id, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
        (user_id, email.lower().strip(), password_hash, created_at),
    )
    db.commit()


def get_auth_by_email(email: str) -> Optional[dict]:
    db = _get_conn()
    row = db.execute(
        "SELECT user_id, email, password_hash, created_at FROM auth_users WHERE email = ?",
        (email.lower().strip(),),
    ).fetchone()
    return dict(row) if row else None


def get_auth_by_user_id(user_id: str) -> Optional[dict]:
    db = _get_conn()
    row = db.execute(
        "SELECT user_id, email, created_at FROM auth_users WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    return dict(row) if row else None


def email_exists(email: str) -> bool:
    return get_auth_by_email(email) is not None


def delete_auth_user(user_id: str) -> None:
    db = _get_conn()
    for table in ("auth_users", "user_integrations", "refresh_tokens"):
        db.execute(f"DELETE FROM {table} WHERE user_id = ?", (user_id,))
    db.commit()


# ── Refresh tokens ───────────────────────────────────────────────────────────

# A used token still works this long: two tabs may refresh at once, and a reload may lose the answer.
REUSE_GRACE_SEC = 30


def save_refresh_token(token_hash: str, user_id: str, family: str, expires_at: float) -> None:
    db = _get_conn()
    db.execute("DELETE FROM refresh_tokens WHERE expires_at < ?", (time.time(),))
    db.execute(
        "INSERT INTO refresh_tokens (token_hash, user_id, family, expires_at) VALUES (?, ?, ?, ?)",
        (token_hash, user_id, family, expires_at),
    )
    db.commit()


def use_refresh_token(token_hash: str) -> Optional[dict]:
    """Spend a token once. A second use after the grace period means it was copied: the whole session ends."""
    db, now = _get_conn(), time.time()
    row = db.execute("SELECT * FROM refresh_tokens WHERE token_hash = ?", (token_hash,)).fetchone()
    if not row or row["expires_at"] < now:
        return None
    if row["used_at"] and now - row["used_at"] > REUSE_GRACE_SEC:
        revoke_session(token_hash)
        return None
    db.execute("UPDATE refresh_tokens SET used_at = COALESCE(used_at, ?) WHERE token_hash = ?", (now, token_hash))
    db.commit()
    return dict(row)


def revoke_session(token_hash: str) -> None:
    """Delete the token and all tokens that came from the same sign-in."""
    db = _get_conn()
    db.execute(
        "DELETE FROM refresh_tokens WHERE family = (SELECT family FROM refresh_tokens WHERE token_hash = ?)",
        (token_hash,),
    )
    db.commit()


# ── Integrations ─────────────────────────────────────────────────────────────

def save_integration(user_id: str, provider: str, token: str, meta: str = "{}") -> None:
    from datetime import datetime, timezone
    db = _get_conn()
    db.execute(
        """INSERT INTO user_integrations (user_id, provider, token, meta, updated_at)
           VALUES (?, ?, ?, ?, ?)
           ON CONFLICT(user_id, provider) DO UPDATE SET
             token=excluded.token, meta=excluded.meta, updated_at=excluded.updated_at""",
        (user_id, provider, token, meta, datetime.now(timezone.utc).isoformat()),
    )
    db.commit()


def get_integration(user_id: str, provider: str) -> Optional[dict]:
    db = _get_conn()
    row = db.execute(
        "SELECT token, meta, updated_at FROM user_integrations WHERE user_id=? AND provider=?",
        (user_id, provider),
    ).fetchone()
    return dict(row) if row else None


def delete_integration(user_id: str, provider: str) -> None:
    db = _get_conn()
    db.execute("DELETE FROM user_integrations WHERE user_id=? AND provider=?", (user_id, provider))
    db.commit()

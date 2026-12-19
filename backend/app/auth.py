"""Role-Based Access Control (traveller, contributor, admin), bcrypt + JWT auth, and Audit Log."""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .router_engine import DATA_DIR

AUTH_DB_PATH = DATA_DIR / "vaanimarg_auth.db"
VALID_ROLES = ("traveller", "contributor", "admin")
_bearer_scheme = HTTPBearer(auto_error=False)


def _jwt_secret() -> str:
    return os.getenv("JWT_SECRET_KEY", "").strip() or "vaanimarg_dev_jwt_secret_change_in_prod"


def _connect() -> sqlite3.Connection:
    AUTH_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(AUTH_DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def ensure_auth_db() -> None:
    with _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'traveller',
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_email TEXT NOT NULL,
                role TEXT NOT NULL,
                action TEXT NOT NULL,
                target TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                ip TEXT NOT NULL DEFAULT ''
            );
            """
        )
        conn.commit()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def create_access_token(email: str, role: str, name: str, expires_hours: int = 24) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": email,
        "role": role,
        "name": name,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=expires_hours)).timestamp()),
    }
    return jwt.encode(payload, _jwt_secret(), algorithm="HS256")


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, _jwt_secret(), algorithms=["HS256"])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token.") from exc


def register_user(email: str, password: str, name: str, role: str = "traveller") -> dict[str, Any]:
    ensure_auth_db()
    norm_email = email.strip().lower()
    norm_role = role.strip().lower()
    if norm_role not in VALID_ROLES:
        raise HTTPException(status_code=422, detail=f"Invalid role. Must be one of {VALID_ROLES}.")
    pw_hash = hash_password(password)
    created = datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (norm_email,)).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="Email is already registered.")
        conn.execute(
            "INSERT INTO users (email, name, role, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
            (norm_email, name.strip(), norm_role, pw_hash, created),
        )
        conn.commit()
    token = create_access_token(norm_email, norm_role, name.strip())
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"email": norm_email, "name": name.strip(), "role": norm_role, "created_at": created},
    }


def authenticate_user(email: str, password: str) -> dict[str, Any]:
    ensure_auth_db()
    norm_email = email.strip().lower()
    with _connect() as conn:
        row = conn.execute("SELECT email, name, role, password_hash, created_at FROM users WHERE email = ?", (norm_email,)).fetchone()
    if not row or not verify_password(password, row["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    token = create_access_token(row["email"], row["role"], row["name"])
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "email": row["email"],
            "name": row["name"],
            "role": row["role"],
            "created_at": row["created_at"],
        },
    }


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> dict[str, Any]:
    if not creds or not creds.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    claims = decode_access_token(creds.credentials)
    email = claims.get("sub")
    role = claims.get("role", "traveller")
    if not email:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token payload.")
    return {"email": email, "role": role, "name": claims.get("name", email)}


def require_roles(*allowed_roles: str) -> Callable[[dict[str, Any]], dict[str, Any]]:
    def _dep(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        if user.get("role") not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.get('role')}' is not permitted. Required: {list(allowed_roles)}.",
            )
        return user
    return _dep


def log_audit(user_email: str, role: str, action: str, target: str, ip: str = "") -> None:
    ensure_auth_db()
    ts = datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        conn.execute(
            "INSERT INTO audit_logs (user_email, role, action, target, timestamp, ip) VALUES (?, ?, ?, ?, ?, ?)",
            (user_email, role, action, target, ts, ip),
        )
        conn.commit()


def get_audit_logs(limit: int = 100) -> list[dict[str, Any]]:
    ensure_auth_db()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, user_email, role, action, target, timestamp, ip FROM audit_logs ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else ""

import base64
import hashlib
import hmac
import json
import os
import sqlite3
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

load_dotenv()

SEC_DB = Path("security.db")
JWT_SECRET = os.getenv("JWT_SECRET", "dev-fallback-secret-set-in-env")
bearer_scheme = HTTPBearer(auto_error=False)


def _hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000).hex()
    return f"{salt}${dk}"


def _verify_password(password: str, stored: str) -> bool:
    try:
        salt, _ = stored.split("$", 1)
        return hmac.compare_digest(_hash_password(password, salt), stored)
    except Exception:
        return False


def init_security_db():
    conn = sqlite3.connect(SEC_DB)
    cur = conn.cursor()
    cur.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('traveller', 'contributor', 'admin'))
        );
        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            username TEXT NOT NULL,
            role TEXT NOT NULL,
            action TEXT NOT NULL,
            detail TEXT NOT NULL
        );
    """)
    # Seed 3 demo accounts (passwords hashed with PBKDF2-SHA256)
    seed_users = [
        ("traveller", "traveller123", "traveller"),
        ("contributor", "contrib123", "contributor"),
        ("admin", "admin123", "admin"),
    ]
    for uname, pwd, role in seed_users:
        exists = cur.execute("SELECT 1 FROM users WHERE username=?", (uname,)).fetchone()
        if not exists:
            cur.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                (uname, _hash_password(pwd), role),
            )
    conn.commit()
    conn.close()


def create_token(username: str, role: str, ttl_sec: int = 86400) -> str:
    payload = {"sub": username, "role": role, "exp": int(time.time()) + ttl_sec}
    b64 = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()
    sig = hmac.new(JWT_SECRET.encode(), b64.encode(), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def decode_token(token: str) -> dict:
    try:
        b64, sig = token.split(".", 1)
        expected = hmac.new(JWT_SECRET.encode(), b64.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            raise ValueError("Invalid signature")
        payload = json.loads(base64.urlsafe_b64decode(b64.encode()).decode())
        if payload.get("exp", 0) < int(time.time()):
            raise ValueError("Token expired")
        return payload
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token")


def authenticate_user(username: str, password: str) -> dict:
    init_security_db()
    conn = sqlite3.connect(SEC_DB)
    row = conn.execute(
        "SELECT username, password_hash, role FROM users WHERE username=?", (username,)
    ).fetchone()
    conn.close()

    if not row or not _verify_password(password, row[1]):
        write_audit(username, "anonymous", "LOGIN_FAILED", "Invalid credentials")
        raise HTTPException(status_code=401, detail="Invalid username or password")

    # Never expose password_hash in API responses
    write_audit(row[0], row[2], "LOGIN_SUCCESS", "Authenticated via /auth/login")
    return {"username": row[0], "role": row[2]}


def write_audit(username: str, role: str, action: str, detail: str):
    """Logs critical actions without exposing raw PII or secrets."""
    init_security_db()
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    conn = sqlite3.connect(SEC_DB)
    conn.execute(
        "INSERT INTO audit_logs (timestamp, username, role, action, detail) VALUES (?, ?, ?, ?, ?)",
        (ts, username, role, action, detail[:200]),
    )
    conn.commit()
    conn.close()


def get_audit_logs(limit: int = 50) -> list[dict]:
    init_security_db()
    conn = sqlite3.connect(SEC_DB)
    conn.row_factory = sqlite3.Row
    rows = [
        dict(r)
        for r in conn.execute(
            "SELECT id, timestamp, username, role, action, detail FROM audit_logs ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    ]
    conn.close()
    return rows


def get_current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)) -> dict:
    if not creds or not creds.credentials:
        raise HTTPException(status_code=401, detail="Login required (missing Bearer token)")
    payload = decode_token(creds.credentials)
    return {"username": payload["sub"], "role": payload["role"]}


def require_roles(*allowed_roles: str):
    def _checker(user: dict = Depends(get_current_user)) -> dict:
        if user["role"] not in allowed_roles:
            write_audit(
                user["username"],
                user["role"],
                "ACCESS_DENIED_403",
                f"Required {list(allowed_roles)}, got {user['role']}",
            )
            raise HTTPException(
                status_code=403,
                detail=f"Forbidden: role '{user['role']}' cannot perform this action (requires {', '.join(allowed_roles)})",
            )
        return user
    return _checker


# Sliding-window rate limiter (returns HTTP 429 when exceeded)
class RateLimiter:
    def __init__(self, max_requests: int = 6, window_sec: int = 30):
        self.max_requests = max_requests
        self.window_sec = window_sec
        self.hits: dict[str, list[float]] = defaultdict(list)

    def __call__(self, request: Request):
        ip = request.client.host if request.client else "local"
        key = f"{ip}:{request.url.path}"
        now = time.time()
        self.hits[key] = [t for t in self.hits[key] if now - t < self.window_sec]
        if len(self.hits[key]) >= self.max_requests:
            raise HTTPException(
                status_code=429,
                detail=f"Rate limit exceeded ({self.max_requests} req / {self.window_sec}s). Try again shortly.",
            )
        self.hits[key].append(now)


ask_rate_limit = RateLimiter(max_requests=6, window_sec=30)
gtfs_rate_limit = RateLimiter(max_requests=10, window_sec=30)
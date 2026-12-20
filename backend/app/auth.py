"""Role-Based Access Control (traveller, contributor, admin), bcrypt + JWT auth, schema, and Audit Log."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .router_engine import DATA_DIR

AUTH_DB_PATH = DATA_DIR / "vaanimarg_auth.db"
VALID_ROLES = ("traveller", "contributor", "admin")
_bearer_scheme = HTTPBearer(auto_error=False)

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "traveller": {
        "search_places",
        "plan_route",
        "live_gps_tracking",
        "turn_by_turn_navigation",
        "view_traffic",
        "share_trip_sms",
        "view_trip_history",
        "basic_issue_report",
        "apply_contributor",
    },
    "contributor": {
        "report_pothole",
        "report_damaged_road",
        "report_traffic_congestion",
        "report_roadblock",
        "report_diversion",
        "upload_road_photo",
        "submit_gps_road_data",
        "suggest_new_road",
        "suggest_map_correction",
        "view_own_contributions",
    },
    "admin": {
        "manage_users",
        "review_contributor_applications",
        "review_contributions",
        "manage_official_map_data",
        "suspend_contributors",
        "view_audit_logs",
    },
}


def _jwt_secret() -> str:
    return os.getenv("JWT_SECRET_KEY", "").strip() or "vaanimarg_dev_jwt_secret_change_in_prod"


def _connect() -> sqlite3.Connection:
    AUTH_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(AUTH_DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _add_column_if_missing(conn: sqlite3.Connection, table: str, col: str, col_def: str) -> None:
    cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if col not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_def}")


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
            CREATE TABLE IF NOT EXISTS roles (
                role_id INTEGER PRIMARY KEY AUTOINCREMENT,
                role_name TEXT UNIQUE NOT NULL
            );
            CREATE TABLE IF NOT EXISTS user_roles (
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                role_id INTEGER NOT NULL REFERENCES roles(role_id) ON DELETE CASCADE,
                assigned_by INTEGER NULL REFERENCES users(id) ON DELETE SET NULL,
                assigned_at TEXT NOT NULL,
                PRIMARY KEY (user_id, role_id)
            );
            CREATE TABLE IF NOT EXISTS contributor_applications (
                application_id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                reason TEXT NOT NULL,
                contribution_interests TEXT NOT NULL DEFAULT '[]',
                guidelines_accepted INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'PENDING',
                evaluation_score INTEGER NOT NULL DEFAULT 0,
                evaluation_breakdown TEXT NOT NULL DEFAULT '{}',
                submitted_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                reapply_after TEXT NULL,
                reviewed_by INTEGER NULL REFERENCES users(id) ON DELETE SET NULL,
                reviewed_at TEXT NULL,
                admin_remarks TEXT NULL,
                rejection_reason TEXT NULL,
                info_request_comments TEXT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_contrib_apps_status_sub ON contributor_applications(status, submitted_at);
            CREATE INDEX IF NOT EXISTS idx_contrib_apps_user ON contributor_applications(user_id);

            CREATE TABLE IF NOT EXISTS contributions (
                contribution_id TEXT PRIMARY KEY,
                contributor_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                contribution_type TEXT NOT NULL,
                description TEXT NOT NULL,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                image_reference TEXT NULL,
                verification_status TEXT NOT NULL DEFAULT 'PENDING',
                is_probation_submission INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_contributions_user ON contributions(contributor_id, created_at);
            CREATE INDEX IF NOT EXISTS idx_contributions_status ON contributions(verification_status, created_at);

            CREATE TABLE IF NOT EXISTS contribution_reviews (
                review_id TEXT PRIMARY KEY,
                contribution_id TEXT NOT NULL REFERENCES contributions(contribution_id) ON DELETE CASCADE,
                admin_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                decision TEXT NOT NULL,
                remarks TEXT NULL,
                reviewed_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS notifications (
                notification_id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                type TEXT NOT NULL DEFAULT 'info',
                is_read INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id, is_read, created_at);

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
        # Idempotent column upgrades on existing users and audit_logs
        _add_column_if_missing(conn, "users", "phone", "TEXT NOT NULL DEFAULT ''")
        _add_column_if_missing(conn, "users", "phone_verified", "INTEGER NOT NULL DEFAULT 0")
        _add_column_if_missing(conn, "users", "account_status", "TEXT NOT NULL DEFAULT 'active'")
        _add_column_if_missing(conn, "users", "contributor_probation", "INTEGER NOT NULL DEFAULT 0")
        _add_column_if_missing(conn, "users", "verified_contributions_count", "INTEGER NOT NULL DEFAULT 0")
        _add_column_if_missing(conn, "users", "warning_count", "INTEGER NOT NULL DEFAULT 0")
        _add_column_if_missing(conn, "users", "contributor_status", "TEXT NOT NULL DEFAULT 'none'")
        _add_column_if_missing(conn, "audit_logs", "target_type", "TEXT NOT NULL DEFAULT ''")
        _add_column_if_missing(conn, "audit_logs", "details_json", "TEXT NOT NULL DEFAULT '{}'")

        for rname in ("TRAVELLER", "CONTRIBUTOR", "ADMIN"):
            conn.execute("INSERT OR IGNORE INTO roles (role_name) VALUES (?)", (rname,))

        # Backfill user_roles for any legacy users missing join rows
        now_ts = datetime.now(timezone.utc).isoformat()
        legacy_users = conn.execute("SELECT id, role FROM users").fetchall()
        role_map = {r["role_name"]: r["role_id"] for r in conn.execute("SELECT role_id, role_name FROM roles").fetchall()}
        for lu in legacy_users:
            uid = lu["id"]
            if "TRAVELLER" in role_map:
                conn.execute(
                    "INSERT OR IGNORE INTO user_roles (user_id, role_id, assigned_at) VALUES (?, ?, ?)",
                    (uid, role_map["TRAVELLER"], now_ts),
                )
            up = str(lu["role"] or "traveller").upper()
            if up in role_map:
                conn.execute(
                    "INSERT OR IGNORE INTO user_roles (user_id, role_id, assigned_at) VALUES (?, ?, ?)",
                    (uid, role_map[up], now_ts),
                )
        conn.commit()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def get_user_effective_roles(conn: sqlite3.Connection, user_id: int, legacy_role: str = "traveller") -> list[str]:
    rows = conn.execute(
        "SELECT r.role_name FROM user_roles ur JOIN roles r ON r.role_id = ur.role_id WHERE ur.user_id = ?",
        (user_id,),
    ).fetchall()
    roles_set = {str(r["role_name"]).lower() for r in rows}
    if legacy_role and legacy_role.lower() in VALID_ROLES:
        roles_set.add(legacy_role.lower())
    roles_set.add("traveller")  # Single-identity inheritance: every active user retains traveller base role
    return [r for r in VALID_ROLES if r in roles_set]


def get_effective_permissions(roles: list[str]) -> list[str]:
    perms: set[str] = set()
    for r in roles:
        perms |= ROLE_PERMISSIONS.get(r.lower(), set())
    return sorted(perms)


def assign_user_role(
    conn: sqlite3.Connection,
    user_id: int,
    role_name: str,
    assigned_by: int | None = None,
) -> None:
    upper = role_name.strip().upper()
    row = conn.execute("SELECT role_id FROM roles WHERE role_name = ?", (upper,)).fetchone()
    if not row:
        raise ValueError(f"Unknown role: {role_name}")
    now_ts = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "INSERT OR IGNORE INTO user_roles (user_id, role_id, assigned_by, assigned_at) VALUES (?, ?, ?, ?)",
        (user_id, row["role_id"], assigned_by, now_ts),
    )


def revoke_user_role(conn: sqlite3.Connection, user_id: int, role_name: str) -> None:
    upper = role_name.strip().upper()
    if upper == "TRAVELLER":
        return  # Base role is never stripped on contributor suspension
    row = conn.execute("SELECT role_id FROM roles WHERE role_name = ?", (upper,)).fetchone()
    if row:
        conn.execute("DELETE FROM user_roles WHERE user_id = ? AND role_id = ?", (user_id, row["role_id"]))


def create_access_token(
    email: str,
    role: str,
    name: str,
    expires_hours: int = 24,
    user_id: int | None = None,
    roles: list[str] | None = None,
) -> str:
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": email,
        "role": role,
        "roles": roles or [role],
        "name": name,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=expires_hours)).timestamp()),
    }
    if user_id is not None:
        payload["uid"] = user_id
    return jwt.encode(payload, _jwt_secret(), algorithm="HS256")


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, _jwt_secret(), algorithms=["HS256"])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token.") from exc


def register_user(
    email: str,
    password: str,
    name: str,
    role: str = "traveller",
    phone: str = "",
) -> dict[str, Any]:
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
        cur = conn.execute(
            "INSERT INTO users (email, name, role, password_hash, created_at, phone) VALUES (?, ?, ?, ?, ?, ?)",
            (norm_email, name.strip(), norm_role, pw_hash, created, phone.strip()),
        )
        uid = int(cur.lastrowid)
        assign_user_role(conn, uid, "TRAVELLER", assigned_by=uid)
        if norm_role != "traveller":
            assign_user_role(conn, uid, norm_role.upper(), assigned_by=uid)
        eff_roles = get_user_effective_roles(conn, uid, norm_role)
        conn.commit()
    token = create_access_token(norm_email, norm_role, name.strip(), user_id=uid, roles=eff_roles)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "user_id": uid,
            "email": norm_email,
            "name": name.strip(),
            "role": norm_role,
            "roles": eff_roles,
            "permissions": get_effective_permissions(eff_roles),
            "created_at": created,
        },
    }


def authenticate_user(email: str, password: str) -> dict[str, Any]:
    ensure_auth_db()
    norm_email = email.strip().lower()
    with _connect() as conn:
        row = conn.execute(
            "SELECT id, email, name, role, password_hash, created_at, phone, phone_verified, "
            "account_status, contributor_probation, verified_contributions_count, warning_count, contributor_status "
            "FROM users WHERE email = ?",
            (norm_email,),
        ).fetchone()
        if not row or not verify_password(password, row["password_hash"]):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
        if row["account_status"] == "suspended":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is suspended.")
        eff_roles = get_user_effective_roles(conn, row["id"], row["role"])
    primary_role = "admin" if "admin" in eff_roles else ("contributor" if "contributor" in eff_roles else "traveller")
    token = create_access_token(row["email"], primary_role, row["name"], user_id=row["id"], roles=eff_roles)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "user_id": row["id"],
            "email": row["email"],
            "name": row["name"],
            "role": primary_role,
            "roles": eff_roles,
            "permissions": get_effective_permissions(eff_roles),
            "phone_verified": bool(row["phone_verified"]),
            "contributor_status": row["contributor_status"],
            "contributor_probation": bool(row["contributor_probation"]),
            "verified_contributions_count": int(row["verified_contributions_count"] or 0),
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
    if not email:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token payload.")

    ensure_auth_db()
    with _connect() as conn:
        row = conn.execute(
            "SELECT id, email, name, role, account_status, phone, phone_verified, "
            "contributor_probation, verified_contributions_count, warning_count, contributor_status, created_at "
            "FROM users WHERE email = ?",
            (str(email).strip().lower(),),
        ).fetchone()
        if row:
            if row["account_status"] == "suspended":
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is suspended.")
            eff_roles = get_user_effective_roles(conn, row["id"], row["role"])
            primary_role = "admin" if "admin" in eff_roles else ("contributor" if "contributor" in eff_roles else "traveller")
            return {
                "user_id": row["id"],
                "email": row["email"],
                "role": primary_role,
                "roles": eff_roles,
                "permissions": get_effective_permissions(eff_roles),
                "name": row["name"],
                "phone": row["phone"],
                "phone_verified": bool(row["phone_verified"]),
                "account_status": row["account_status"],
                "contributor_probation": bool(row["contributor_probation"]),
                "verified_contributions_count": int(row["verified_contributions_count"] or 0),
                "warning_count": int(row["warning_count"] or 0),
                "contributor_status": row["contributor_status"],
                "created_at": row["created_at"],
            }
    # Fallback for stateless unit-test tokens without a DB row
    claim_role = str(claims.get("role", "traveller")).lower()
    claim_roles = [str(r).lower() for r in (claims.get("roles") or [claim_role])]
    if "traveller" not in claim_roles:
        claim_roles.insert(0, "traveller")
    return {
        "user_id": claims.get("uid"),
        "email": email,
        "role": claim_role,
        "roles": claim_roles,
        "permissions": get_effective_permissions(claim_roles),
        "name": claims.get("name", email),
        "phone": "",
        "phone_verified": False,
        "account_status": "active",
        "contributor_probation": False,
        "verified_contributions_count": 0,
        "warning_count": 0,
        "contributor_status": "none",
        "created_at": "",
    }


def require_roles(*allowed_roles: str) -> Callable[[dict[str, Any]], dict[str, Any]]:
    allowed_set = {r.lower() for r in allowed_roles}

    def _dep(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        user_roles = {str(r).lower() for r in (user.get("roles") or [user.get("role", "traveller")])}
        if not (user_roles & allowed_set):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.get('role')}' is not permitted. Required: {list(allowed_roles)}.",
            )
        return user

    return _dep


def log_audit(
    user_email: str,
    role: str,
    action: str,
    target: str,
    ip: str = "",
    target_type: str = "",
    details: dict[str, Any] | None = None,
) -> None:
    ensure_auth_db()
    ts = datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        conn.execute(
            "INSERT INTO audit_logs (user_email, role, action, target, timestamp, ip, target_type, details_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                user_email,
                role,
                action,
                target,
                ts,
                ip,
                target_type,
                json.dumps(details or {}, ensure_ascii=False),
            ),
        )
        conn.commit()


def get_audit_logs(limit: int = 100) -> list[dict[str, Any]]:
    ensure_auth_db()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, user_email, role, action, target, timestamp, ip, target_type, details_json "
            "FROM audit_logs ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else ""

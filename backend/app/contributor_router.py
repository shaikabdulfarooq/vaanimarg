"""Role-Based Contributor Registration, Approval, Probation, and Verification APIs."""

from __future__ import annotations

import json
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from .auth import (
    _connect,
    assign_user_role,
    authenticate_user,
    client_ip,
    ensure_auth_db,
    get_audit_logs,
    get_current_user,
    get_effective_permissions,
    get_user_effective_roles,
    log_audit,
    register_user,
    require_roles,
    revoke_user_role,
)
from .router_engine import DATA_DIR

contributor_router = APIRouter(prefix="/api", tags=["contributor"])

CONTRIBUTOR_REAPPLY_COOLDOWN_DAYS = int(os.getenv("CONTRIBUTOR_REAPPLY_COOLDOWN_DAYS", "7"))
CONTRIBUTOR_PROBATION_COUNT = int(os.getenv("CONTRIBUTOR_PROBATION_COUNT", "10"))
UPLOADS_DIR = DATA_DIR / "uploads" / "contributions"
ALLOWED_IMAGE_MIMES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB

CONTRIBUTION_TYPES = (
    "pothole",
    "damaged_road",
    "traffic_congestion",
    "roadblock",
    "diversion",
    "new_road",
    "map_correction",
    "auto_stand",
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _create_notification(
    conn: Any,
    user_id: int,
    title: str,
    message: str,
    notif_type: str = "info",
) -> None:
    nid = f"notif_{uuid.uuid4().hex[:12]}"
    conn.execute(
        "INSERT INTO notifications (notification_id, user_id, title, message, type, is_read, created_at) "
        "VALUES (?, ?, ?, ?, ?, 0, ?)",
        (nid, user_id, title, message, notif_type, _now_iso()),
    )


def compute_evaluation_score(
    conn: Any,
    user_row: dict[str, Any],
    reason: str,
    guidelines_accepted: bool,
) -> tuple[int, dict[str, Any]]:
    """Compute advisory 100-point score for Admin review (never auto-decides)."""
    uid = int(user_row["id"])
    name_ok = len(str(user_row.get("name") or "").strip()) >= 2
    email_ok = "@" in str(user_row.get("email") or "")
    phone_present = len(str(user_row.get("phone") or "").strip()) >= 7
    profile_pts = (5 if name_ok else 0) + (5 if email_ok else 0) + (5 if phone_present else 0)

    phone_pts = 15 if user_row.get("phone_verified") else 0

    age_days = 0
    try:
        created_dt = datetime.fromisoformat(str(user_row.get("created_at") or "").replace("Z", "+00:00"))
        age_days = max(0, (datetime.now(timezone.utc) - created_dt).days)
    except Exception:
        age_days = 0
    activity_pts = min(10, 5 + min(5, age_days))

    clean_reason = (reason or "").strip()
    if len(clean_reason) >= 80:
        reason_pts = 20
    elif len(clean_reason) >= 40:
        reason_pts = 16
    elif len(clean_reason) >= 20:
        reason_pts = 12
    else:
        reason_pts = 6

    guidelines_pts = 20 if guidelines_accepted else 0

    stats = conn.execute(
        "SELECT verification_status, COUNT(*) as cnt FROM contributions WHERE contributor_id = ? GROUP BY verification_status",
        (uid,),
    ).fetchall()
    counts = {r["verification_status"]: int(r["cnt"]) for r in stats}
    approved_c = counts.get("APPROVED", 0)
    rejected_c = counts.get("REJECTED", 0) + counts.get("FLAGGED", 0)
    reviewed_total = approved_c + rejected_c
    is_new_applicant = reviewed_total == 0
    if is_new_applicant:
        history_pts = 12  # Neutral baseline so brand-new applicants are not unfairly penalized
        history_note = "New Applicant — Neutral Baseline (12/20)"
    else:
        history_pts = int(round((approved_c / reviewed_total) * 20))
        history_note = f"{approved_c} approved / {reviewed_total} reviewed"

    total = profile_pts + phone_pts + activity_pts + reason_pts + guidelines_pts + history_pts
    if total >= 80:
        band = "Recommended for approval"
    elif total >= 60:
        band = "Further review"
    else:
        band = "Review deficiencies"

    deficiencies: list[str] = []
    if not user_row.get("phone_verified"):
        deficiencies.append("Mobile number not verified")
    if not phone_present:
        deficiencies.append("Phone number missing from profile")
    if len(clean_reason) < 25:
        deficiencies.append("Short contribution reason")
    if not guidelines_accepted:
        deficiencies.append("Community guidelines not accepted")

    breakdown = {
        "total_score": total,
        "advisory_band": band,
        "is_new_applicant": is_new_applicant,
        "history_note": history_note,
        "verified_violations": int(user_row.get("warning_count") or 0),
        "deficiencies": deficiencies,
        "criteria": [
            {"key": "profile_completeness", "label": "Profile completeness", "score": profile_pts, "max": 15},
            {"key": "phone_verified", "label": "Mobile number verification", "score": phone_pts, "max": 15},
            {"key": "account_activity", "label": "Account activity", "score": activity_pts, "max": 10},
            {"key": "reason_quality", "label": "Reason for contribution", "score": reason_pts, "max": 20},
            {"key": "guidelines_accepted", "label": "Community guideline agreement", "score": guidelines_pts, "max": 20},
            {"key": "contribution_quality", "label": "Previous contribution quality", "score": history_pts, "max": 20},
        ],
    }
    return total, breakdown


# ---------------------------------------------------------------------------
# Auth & Profile
# ---------------------------------------------------------------------------

class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=4, max_length=160)
    password: str = Field(..., min_length=6, max_length=128)
    name: str = Field(..., min_length=2, max_length=100)
    phone: str = Field(default="", max_length=24)
    intended_role: str = Field(default="traveller")
    reason: str = Field(default="", max_length=1500)
    contribution_interests: list[str] = Field(default_factory=list)
    guidelines_accepted: bool = Field(default=False)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=4, max_length=160)
    password: str = Field(..., min_length=1, max_length=128)


class PhoneVerifyRequest(BaseModel):
    phone: str = Field(..., min_length=7, max_length=24)


@contributor_router.post("/auth/register", status_code=status.HTTP_201_CREATED)
def api_register(req: RegisterRequest, request: Request) -> dict[str, Any]:
    ensure_auth_db()
    # Anti-tampering: always assign TRAVELLER on public signup regardless of payload
    intended = (req.intended_role or "traveller").strip().lower()
    if intended not in ("traveller", "contributor"):
        intended = "traveller"

    if intended == "contributor":
        if len(req.reason.strip()) < 15:
            raise HTTPException(status_code=422, detail="Please provide a meaningful reason (at least 15 characters) to apply as a Contributor.")
        if not req.contribution_interests:
            raise HTTPException(status_code=422, detail="Select at least one contribution area.")
        if not req.guidelines_accepted:
            raise HTTPException(status_code=422, detail="You must accept the Contributor community guidelines.")

    reg = register_user(
        email=req.email,
        password=req.password,
        name=req.name,
        role="traveller",
        phone=req.phone,
    )
    uid = int(reg["user"]["user_id"])
    app_summary: dict[str, Any] | None = None

    if intended == "contributor":
        with _connect() as conn:
            urow = dict(conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone())
            score, breakdown = compute_evaluation_score(conn, urow, req.reason, req.guidelines_accepted)
            app_id = f"app_{uuid.uuid4().hex[:12]}"
            now_ts = _now_iso()
            conn.execute(
                "INSERT INTO contributor_applications "
                "(application_id, user_id, reason, contribution_interests, guidelines_accepted, status, "
                "evaluation_score, evaluation_breakdown, submitted_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, 'PENDING', ?, ?, ?, ?)",
                (
                    app_id,
                    uid,
                    req.reason.strip(),
                    json.dumps(req.contribution_interests, ensure_ascii=False),
                    1 if req.guidelines_accepted else 0,
                    score,
                    json.dumps(breakdown, ensure_ascii=False),
                    now_ts,
                    now_ts,
                ),
            )
            _create_notification(
                conn,
                uid,
                "Contributor Application Pending",
                "Your Traveller account is active immediately. Your Contributor application is awaiting Admin review.",
                "pending",
            )
            conn.commit()
            app_summary = {"application_id": app_id, "status": "PENDING", "submitted_at": now_ts}

    log_audit(reg["user"]["email"], "traveller", "USER_REGISTER", f"user:{uid}", ip=client_ip(request), target_type="user")
    reg["contributor_application"] = app_summary
    reg["message"] = (
        "Traveller access is active immediately while your Contributor application awaits Admin approval."
        if app_summary else "Welcome to VaaniMarg! Traveller account activated."
    )
    return reg


@contributor_router.post("/auth/login")
def api_login(req: LoginRequest, request: Request) -> dict[str, Any]:
    res = authenticate_user(req.email, req.password)
    log_audit(res["user"]["email"], res["user"]["role"], "USER_LOGIN", f"user:{res['user']['user_id']}", ip=client_ip(request), target_type="user")
    return res


@contributor_router.post("/auth/verify-phone")
def api_verify_phone(req: PhoneVerifyRequest, user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    uid = user.get("user_id")
    if not uid:
        raise HTTPException(status_code=400, detail="User record required.")
    clean_phone = re.sub(r"[^\d+]", "", req.phone.strip())
    if len(clean_phone) < 7:
        raise HTTPException(status_code=422, detail="Enter a valid phone number.")
    with _connect() as conn:
        conn.execute("UPDATE users SET phone = ?, phone_verified = 1 WHERE id = ?", (clean_phone, uid))
        conn.commit()
    return {"status": "ok", "phone": clean_phone, "phone_verified": True}


@contributor_router.get("/auth/me")
def api_auth_me(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    ensure_auth_db()
    uid = user.get("user_id")
    latest_app: dict[str, Any] | None = None
    unread_count = 0
    if uid:
        with _connect() as conn:
            row = conn.execute(
                "SELECT application_id, status, reason, contribution_interests, submitted_at, updated_at, "
                "reapply_after, admin_remarks, rejection_reason, info_request_comments "
                "FROM contributor_applications WHERE user_id = ? ORDER BY submitted_at DESC LIMIT 1",
                (uid,),
            ).fetchone()
            if row:
                latest_app = dict(row)
                latest_app["contribution_interests"] = json.loads(latest_app.get("contribution_interests") or "[]")
            unread_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM notifications WHERE user_id = ? AND is_read = 0",
                (uid,),
            ).fetchone()
            unread_count = int(unread_row["cnt"]) if unread_row else 0

    v_count = int(user.get("verified_contributions_count") or 0)
    on_probation = bool(user.get("contributor_probation"))
    prob_remaining = max(0, CONTRIBUTOR_PROBATION_COUNT - v_count) if on_probation else 0
    return {
        **user,
        "probation_remaining": prob_remaining,
        "probation_limit": CONTRIBUTOR_PROBATION_COUNT,
        "latest_application": latest_app,
        "unread_notifications": unread_count,
    }


# ---------------------------------------------------------------------------
# Contributor Applications (Traveller -> Contributor)
# ---------------------------------------------------------------------------

class ContributorAppCreateRequest(BaseModel):
    reason: str = Field(..., min_length=15, max_length=1500)
    contribution_interests: list[str] = Field(..., min_length=1)
    guidelines_accepted: bool = Field(...)
    phone: str | None = Field(default=None, max_length=24)


@contributor_router.post("/contributor-applications", status_code=status.HTTP_201_CREATED)
def create_contributor_application(
    req: ContributorAppCreateRequest,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    ensure_auth_db()
    uid = user.get("user_id")
    if not uid:
        raise HTTPException(status_code=400, detail="Registered user account required.")
    if "contributor" in (user.get("roles") or []):
        raise HTTPException(status_code=409, detail="You already have Contributor permissions.")
    if not req.guidelines_accepted:
        raise HTTPException(status_code=422, detail="You must accept the Contributor community guidelines.")

    with _connect() as conn:
        active = conn.execute(
            "SELECT application_id, status FROM contributor_applications "
            "WHERE user_id = ? AND status IN ('PENDING', 'INFO_REQUESTED') LIMIT 1",
            (uid,),
        ).fetchone()
        if active:
            raise HTTPException(
                status_code=409,
                detail=f"You already have an active application ({active['status']}).",
            )

        last_rej = conn.execute(
            "SELECT reapply_after FROM contributor_applications "
            "WHERE user_id = ? AND status = 'REJECTED' ORDER BY reviewed_at DESC LIMIT 1",
            (uid,),
        ).fetchone()
        if last_rej and last_rej["reapply_after"]:
            try:
                elig_dt = datetime.fromisoformat(last_rej["reapply_after"].replace("Z", "+00:00"))
                if datetime.now(timezone.utc) < elig_dt:
                    raise HTTPException(
                        status_code=403,
                        detail=f"Reapplication cooldown active until {elig_dt.date().isoformat()}.",
                    )
            except HTTPException:
                raise
            except Exception:
                pass

        if req.phone:
            clean_p = re.sub(r"[^\d+]", "", req.phone.strip())
            if len(clean_p) >= 7:
                conn.execute("UPDATE users SET phone = ? WHERE id = ?", (clean_p, uid))

        urow = dict(conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone())
        score, breakdown = compute_evaluation_score(conn, urow, req.reason, req.guidelines_accepted)
        app_id = f"app_{uuid.uuid4().hex[:12]}"
        now_ts = _now_iso()
        conn.execute(
            "INSERT INTO contributor_applications "
            "(application_id, user_id, reason, contribution_interests, guidelines_accepted, status, "
            "evaluation_score, evaluation_breakdown, submitted_at, updated_at) "
            "VALUES (?, ?, ?, ?, 1, 'PENDING', ?, ?, ?, ?)",
            (
                app_id,
                uid,
                req.reason.strip(),
                json.dumps(req.contribution_interests, ensure_ascii=False),
                score,
                json.dumps(breakdown, ensure_ascii=False),
                now_ts,
                now_ts,
            ),
        )
        _create_notification(
            conn,
            uid,
            "Contributor Application Submitted",
            "Your Contributor application is pending Admin review. You retain full Traveller access.",
            "pending",
        )
        conn.commit()

    log_audit(user["email"], user["role"], "CONTRIB_APP_SUBMIT", app_id, ip=client_ip(request), target_type="contributor_application")
    return {
        "application_id": app_id,
        "status": "PENDING",
        "submitted_at": now_ts,
        "message": "Your application is awaiting Admin review.",
    }


@contributor_router.get("/contributor-applications/me")
def get_my_applications(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    ensure_auth_db()
    uid = user.get("user_id")
    if not uid:
        return {"applications": []}
    with _connect() as conn:
        rows = conn.execute(
            "SELECT application_id, reason, contribution_interests, guidelines_accepted, status, "
            "submitted_at, updated_at, reapply_after, admin_remarks, rejection_reason, info_request_comments "
            "FROM contributor_applications WHERE user_id = ? ORDER BY submitted_at DESC",
            (uid,),
        ).fetchall()
    apps = []
    for r in rows:
        d = dict(r)
        d["contribution_interests"] = json.loads(d.get("contribution_interests") or "[]")
        d["guidelines_accepted"] = bool(d.get("guidelines_accepted"))
        apps.append(d)
    return {"applications": apps}


@contributor_router.put("/contributor-applications/{application_id}/resubmit")
def resubmit_application(
    application_id: str,
    req: ContributorAppCreateRequest,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    ensure_auth_db()
    uid = user.get("user_id")
    if not uid:
        raise HTTPException(status_code=400, detail="Registered user required.")
    if not req.guidelines_accepted:
        raise HTTPException(status_code=422, detail="Community guidelines must be accepted.")

    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM contributor_applications WHERE application_id = ?",
            (application_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Application not found.")
        if int(row["user_id"]) != int(uid):
            raise HTTPException(status_code=403, detail="You can only resubmit your own application.")
        if row["status"] != "INFO_REQUESTED":
            raise HTTPException(status_code=409, detail=f"Cannot resubmit application in status '{row['status']}'.")

        urow = dict(conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone())
        score, breakdown = compute_evaluation_score(conn, urow, req.reason, req.guidelines_accepted)
        now_ts = _now_iso()
        conn.execute(
            "UPDATE contributor_applications SET reason = ?, contribution_interests = ?, guidelines_accepted = 1, "
            "status = 'PENDING', evaluation_score = ?, evaluation_breakdown = ?, updated_at = ? "
            "WHERE application_id = ?",
            (
                req.reason.strip(),
                json.dumps(req.contribution_interests, ensure_ascii=False),
                score,
                json.dumps(breakdown, ensure_ascii=False),
                now_ts,
                application_id,
            ),
        )
        _create_notification(
            conn,
            uid,
            "Application Resubmitted",
            "Your updated Contributor application has been resubmitted for Admin review.",
            "pending",
        )
        conn.commit()

    log_audit(user["email"], user["role"], "CONTRIB_APP_RESUBMIT", application_id, ip=client_ip(request), target_type="contributor_application")
    return {"application_id": application_id, "status": "PENDING", "updated_at": now_ts}


# ---------------------------------------------------------------------------
# Contributions & Probation
# ---------------------------------------------------------------------------

class ContributionCreateRequest(BaseModel):
    contribution_type: str = Field(...)
    description: str = Field(..., min_length=5, max_length=1000)
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)


@contributor_router.post("/contributions", status_code=status.HTTP_201_CREATED)
async def submit_contribution(
    request: Request,
    user: dict[str, Any] = Depends(require_roles("contributor", "admin")),
) -> dict[str, Any]:
    ensure_auth_db()
    uid = user.get("user_id")
    if not uid:
        raise HTTPException(status_code=400, detail="Registered user account required.")

    ctype = (request.headers.get("content-type") or "").lower()
    image_ref: str | None = None

    if "multipart/form-data" in ctype:
        form = await request.form()
        contrib_type = str(form.get("contribution_type") or "").strip().lower()
        description = str(form.get("description") or "").strip()
        try:
            lat = float(str(form.get("latitude") or ""))
            lon = float(str(form.get("longitude") or ""))
        except Exception as exc:
            raise HTTPException(status_code=422, detail="Valid latitude and longitude are required.") from exc

        upload = form.get("photo") or form.get("image")
        if upload is not None and hasattr(upload, "read"):
            mime = (getattr(upload, "content_type", "") or "").lower()
            raw_bytes = await upload.read()
            if len(raw_bytes) > 0:
                if mime not in ALLOWED_IMAGE_MIMES:
                    raise HTTPException(status_code=422, detail="Only JPEG, PNG, or WebP images are allowed.")
                if len(raw_bytes) > MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=422, detail="Image exceeds 5 MB limit.")
                ext = ".jpg" if "jpeg" in mime or "jpg" in mime else (".webp" if "webp" in mime else ".png")
                safe_name = f"road_{uuid.uuid4().hex[:14]}{ext}"
                UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
                (UPLOADS_DIR / safe_name).write_bytes(raw_bytes)
                image_ref = f"uploads/contributions/{safe_name}"
    else:
        body = await request.json()
        parsed = ContributionCreateRequest(**body)
        contrib_type = parsed.contribution_type.strip().lower()
        description = parsed.description.strip()
        lat = parsed.latitude
        lon = parsed.longitude

    if contrib_type not in CONTRIBUTION_TYPES:
        raise HTTPException(status_code=422, detail=f"Invalid contribution_type. Allowed: {CONTRIBUTION_TYPES}")
    if len(description) < 5:
        raise HTTPException(status_code=422, detail="Description must be at least 5 characters.")
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        raise HTTPException(status_code=422, detail="Coordinates out of bounds.")

    cid = f"contrib_{uuid.uuid4().hex[:12]}"
    is_prob = 1 if user.get("contributor_probation") else 0
    now_ts = _now_iso()
    with _connect() as conn:
        conn.execute(
            "INSERT INTO contributions "
            "(contribution_id, contributor_id, contribution_type, description, latitude, longitude, "
            "image_reference, verification_status, is_probation_submission, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, 'PENDING', ?, ?)",
            (cid, uid, contrib_type, description, lat, lon, image_ref, is_prob, now_ts),
        )
        conn.commit()

    log_audit(user["email"], user["role"], "CONTRIBUTION_SUBMIT", cid, ip=client_ip(request), target_type="contribution")
    return {
        "contribution_id": cid,
        "verification_status": "PENDING",
        "is_probation_submission": bool(is_prob),
        "image_reference": image_ref,
        "created_at": now_ts,
        "message": "Submitted for Admin verification before publishing to official map data.",
    }


@contributor_router.get("/contributions/me")
def get_my_contributions(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    ensure_auth_db()
    uid = user.get("user_id")
    if not uid:
        return {"contributions": []}
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT c.*, cr.decision AS review_decision, cr.remarks AS review_remarks, cr.reviewed_at
            FROM contributions c
            LEFT JOIN contribution_reviews cr ON cr.contribution_id = c.contribution_id
            WHERE c.contributor_id = ?
            ORDER BY c.created_at DESC
            """,
            (uid,),
        ).fetchall()
    return {"contributions": [dict(r) for r in rows]}


# ---------------------------------------------------------------------------
# Admin Endpoints (Strictly ADMIN Role Only)
# ---------------------------------------------------------------------------

class ApplicationReviewRequest(BaseModel):
    decision: str = Field(...)
    admin_remarks: str = Field(default="", max_length=1000)
    rejection_reason: str = Field(default="", max_length=1000)


class ContributorStatusRequest(BaseModel):
    action: str = Field(...)
    reason: str = Field(default="", max_length=500)


class ContributionReviewRequest(BaseModel):
    decision: str = Field(...)
    remarks: str = Field(default="", max_length=1000)


@contributor_router.get("/admin/contributor-applications")
def admin_list_applications(
    status_filter: str = Query(default="", alias="status"),
    search: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    _: dict[str, Any] = Depends(require_roles("admin")),
) -> dict[str, Any]:
    ensure_auth_db()
    with _connect() as conn:
        sum_rows = conn.execute(
            "SELECT status, COUNT(*) AS cnt FROM contributor_applications GROUP BY status"
        ).fetchall()
        counts = {r["status"]: int(r["cnt"]) for r in sum_rows}
        summary = {
            "total": sum(counts.values()),
            "pending": counts.get("PENDING", 0),
            "approved": counts.get("APPROVED", 0),
            "rejected": counts.get("REJECTED", 0),
            "info_requested": counts.get("INFO_REQUESTED", 0),
        }

        where = ["1=1"]
        params: list[Any] = []
        if status_filter.strip():
            where.append("ca.status = ?")
            params.append(status_filter.strip().upper())
        if search.strip():
            like = f"%{search.strip().lower()}%"
            where.append("(lower(u.name) LIKE ? OR lower(u.email) LIKE ? OR ca.application_id LIKE ?)")
            params.extend([like, like, like])

        offset = (page - 1) * limit
        rows = conn.execute(
            f"""
            SELECT ca.application_id, ca.user_id, ca.status, ca.evaluation_score, ca.submitted_at, ca.updated_at,
                   ca.contribution_interests, ca.guidelines_accepted,
                   u.name AS applicant_name, u.email AS applicant_email, u.phone_verified, u.contributor_status
            FROM contributor_applications ca
            JOIN users u ON u.id = ca.user_id
            WHERE {' AND '.join(where)}
            ORDER BY CASE ca.status WHEN 'PENDING' THEN 0 WHEN 'INFO_REQUESTED' THEN 1 ELSE 2 END, ca.submitted_at DESC
            LIMIT ? OFFSET ?
            """,
            (*params, limit, offset),
        ).fetchall()

    items = []
    for r in rows:
        d = dict(r)
        d["contribution_interests"] = json.loads(d.get("contribution_interests") or "[]")
        d["phone_verified"] = bool(d.get("phone_verified"))
        items.append(d)
    return {"summary": summary, "applications": items, "page": page, "limit": limit}


@contributor_router.get("/admin/contributor-applications/{application_id}")
def admin_get_application_detail(
    application_id: str,
    _: dict[str, Any] = Depends(require_roles("admin")),
) -> dict[str, Any]:
    ensure_auth_db()
    with _connect() as conn:
        row = conn.execute(
            """
            SELECT ca.*, u.name AS applicant_name, u.email AS applicant_email, u.phone AS applicant_phone,
                   u.phone_verified, u.created_at AS user_registered_at, u.warning_count, u.contributor_status,
                   u.verified_contributions_count
            FROM contributor_applications ca
            JOIN users u ON u.id = ca.user_id
            WHERE ca.application_id = ?
            """,
            (application_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Application not found.")
        uid = int(row["user_id"])
        urow = dict(conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone())
        score, breakdown = compute_evaluation_score(conn, urow, row["reason"], bool(row["guidelines_accepted"]))
        past_contribs = [
            dict(c)
            for c in conn.execute(
                "SELECT contribution_id, contribution_type, verification_status, created_at "
                "FROM contributions WHERE contributor_id = ? ORDER BY created_at DESC LIMIT 10",
                (uid,),
            ).fetchall()
        ]
    app_doc = dict(row)
    app_doc["contribution_interests"] = json.loads(app_doc.get("contribution_interests") or "[]")
    app_doc["guidelines_accepted"] = bool(app_doc.get("guidelines_accepted"))
    app_doc["phone_verified"] = bool(app_doc.get("phone_verified"))
    app_doc["evaluation_score"] = score
    app_doc["evaluation_breakdown"] = breakdown
    app_doc["past_contributions"] = past_contribs
    return {"application": app_doc}


@contributor_router.post("/admin/contributor-applications/{application_id}/review")
def admin_review_application(
    application_id: str,
    req: ApplicationReviewRequest,
    request: Request,
    admin: dict[str, Any] = Depends(require_roles("admin")),
) -> dict[str, Any]:
    ensure_auth_db()
    decision = req.decision.strip().upper()
    if decision not in ("APPROVE", "REJECT", "REQUEST_MORE_INFO"):
        raise HTTPException(status_code=422, detail="decision must be APPROVE, REJECT, or REQUEST_MORE_INFO.")
    if decision == "REJECT" and len(req.rejection_reason.strip()) < 3:
        raise HTTPException(status_code=422, detail="rejection_reason is required when rejecting an application.")

    admin_uid = admin.get("user_id")
    now_dt = datetime.now(timezone.utc)
    now_ts = now_dt.isoformat()

    with _connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        app_row = conn.execute(
            "SELECT * FROM contributor_applications WHERE application_id = ?",
            (application_id,),
        ).fetchone()
        if not app_row:
            conn.rollback()
            raise HTTPException(status_code=404, detail="Application not found.")

        applicant_uid = int(app_row["user_id"])
        if admin_uid is not None and int(admin_uid) == applicant_uid:
            conn.rollback()
            raise HTTPException(status_code=403, detail="Self-approval or self-review is strictly prohibited.")

        if app_row["status"] == "APPROVED" and decision == "APPROVE":
            conn.rollback()
            raise HTTPException(status_code=409, detail="Application is already approved.")

        applicant = conn.execute("SELECT email, name FROM users WHERE id = ?", (applicant_uid,)).fetchone()
        if decision == "APPROVE":
            conn.execute(
                "UPDATE contributor_applications SET status = 'APPROVED', reviewed_by = ?, reviewed_at = ?, "
                "admin_remarks = ?, updated_at = ? WHERE application_id = ?",
                (admin_uid, now_ts, req.admin_remarks.strip(), now_ts, application_id),
            )
            assign_user_role(conn, applicant_uid, "TRAVELLER", assigned_by=admin_uid)
            assign_user_role(conn, applicant_uid, "CONTRIBUTOR", assigned_by=admin_uid)
            conn.execute(
                "UPDATE users SET role = CASE WHEN role = 'admin' THEN 'admin' ELSE 'contributor' END, "
                "contributor_probation = 1, contributor_status = 'probation' WHERE id = ?",
                (applicant_uid,),
            )
            _create_notification(
                conn,
                applicant_uid,
                "Contributor Access Approved!",
                f"Your Contributor application is approved (Probation: first {CONTRIBUTOR_PROBATION_COUNT} submissions reviewed closely). All Traveller features remain active.",
                "approved",
            )
            new_status = "APPROVED"
        elif decision == "REJECT":
            reapply_ts = (now_dt + timedelta(days=CONTRIBUTOR_REAPPLY_COOLDOWN_DAYS)).isoformat()
            conn.execute(
                "UPDATE contributor_applications SET status = 'REJECTED', reviewed_by = ?, reviewed_at = ?, "
                "rejection_reason = ?, admin_remarks = ?, reapply_after = ?, updated_at = ? WHERE application_id = ?",
                (admin_uid, now_ts, req.rejection_reason.strip(), req.admin_remarks.strip(), reapply_ts, now_ts, application_id),
            )
            _create_notification(
                conn,
                applicant_uid,
                "Contributor Application Update",
                f"Your application was not approved: {req.rejection_reason.strip()}. Your Traveller access remains unaffected.",
                "rejected",
            )
            new_status = "REJECTED"
        else:
            conn.execute(
                "UPDATE contributor_applications SET status = 'INFO_REQUESTED', reviewed_by = ?, reviewed_at = ?, "
                "info_request_comments = ?, admin_remarks = ?, updated_at = ? WHERE application_id = ?",
                (admin_uid, now_ts, req.admin_remarks.strip(), req.admin_remarks.strip(), now_ts, application_id),
            )
            _create_notification(
                conn,
                applicant_uid,
                "More Info Requested",
                f"Admin requested more details on your Contributor application: {req.admin_remarks.strip()}",
                "info_requested",
            )
            new_status = "INFO_REQUESTED"
        conn.commit()

    log_audit(
        admin["email"],
        admin["role"],
        f"CONTRIB_APP_{decision}",
        application_id,
        ip=client_ip(request),
        target_type="contributor_application",
        details={"applicant_email": applicant["email"] if applicant else "", "decision": decision},
    )
    return {"status": new_status, "application_id": application_id, "reviewed_at": now_ts}


@contributor_router.post("/admin/contributors/{user_id}/status")
def admin_update_contributor_status(
    user_id: int,
    req: ContributorStatusRequest,
    request: Request,
    admin: dict[str, Any] = Depends(require_roles("admin")),
) -> dict[str, Any]:
    ensure_auth_db()
    act = req.action.strip().upper()
    if act not in ("SUSPEND", "REACTIVATE"):
        raise HTTPException(status_code=422, detail="action must be SUSPEND or REACTIVATE.")
    if admin.get("user_id") == user_id:
        raise HTTPException(status_code=403, detail="Cannot suspend or modify your own admin account.")

    with _connect() as conn:
        u = conn.execute("SELECT id, email, verified_contributions_count FROM users WHERE id = ?", (user_id,)).fetchone()
        if not u:
            raise HTTPException(status_code=404, detail="User not found.")
        if act == "SUSPEND":
            revoke_user_role(conn, user_id, "CONTRIBUTOR")
            conn.execute(
                "UPDATE users SET contributor_status = 'suspended', "
                "role = CASE WHEN role = 'admin' THEN 'admin' ELSE 'traveller' END WHERE id = ?",
                (user_id,),
            )
            _create_notification(
                conn,
                user_id,
                "Contributor Privileges Suspended",
                f"Your Contributor access was suspended ({req.reason or 'policy review'}). Basic Traveller navigation remains active.",
                "warning",
            )
            new_cstatus = "suspended"
        else:
            assign_user_role(conn, user_id, "TRAVELLER", assigned_by=admin.get("user_id"))
            assign_user_role(conn, user_id, "CONTRIBUTOR", assigned_by=admin.get("user_id"))
            v_cnt = int(u["verified_contributions_count"] or 0)
            new_cstatus = "trusted" if v_cnt >= CONTRIBUTOR_PROBATION_COUNT else "probation"
            conn.execute(
                "UPDATE users SET contributor_status = ?, contributor_probation = ?, "
                "role = CASE WHEN role = 'admin' THEN 'admin' ELSE 'contributor' END WHERE id = ?",
                (new_cstatus, 1 if new_cstatus == "probation" else 0, user_id),
            )
            _create_notification(
                conn,
                user_id,
                "Contributor Privileges Reactivated",
                "Your Contributor access has been reactivated.",
                "approved",
            )
        conn.commit()

    log_audit(
        admin["email"],
        admin["role"],
        f"CONTRIBUTOR_{act}",
        f"user:{user_id}",
        ip=client_ip(request),
        target_type="user",
        details={"target_email": u["email"], "reason": req.reason},
    )
    return {"status": "ok", "user_id": user_id, "contributor_status": new_cstatus}


@contributor_router.get("/admin/contributions")
def admin_list_contributions(
    status_filter: str = Query(default="", alias="status"),
    probation_only: bool = Query(default=False),
    contrib_type: str = Query(default="", alias="type"),
    _: dict[str, Any] = Depends(require_roles("admin")),
) -> dict[str, Any]:
    ensure_auth_db()
    where = ["1=1"]
    params: list[Any] = []
    if status_filter.strip():
        where.append("c.verification_status = ?")
        params.append(status_filter.strip().upper())
    if probation_only:
        where.append("c.is_probation_submission = 1")
    if contrib_type.strip():
        where.append("c.contribution_type = ?")
        params.append(contrib_type.strip().lower())

    with _connect() as conn:
        rows = conn.execute(
            f"""
            SELECT c.*, u.name AS contributor_name, u.email AS contributor_email, u.contributor_status
            FROM contributions c
            JOIN users u ON u.id = c.contributor_id
            WHERE {' AND '.join(where)}
            ORDER BY CASE c.verification_status WHEN 'PENDING' THEN 0 ELSE 1 END, c.created_at DESC
            LIMIT 100
            """,
            tuple(params),
        ).fetchall()
    return {"contributions": [dict(r) for r in rows]}


@contributor_router.post("/admin/contributions/{contribution_id}/review")
def admin_review_contribution(
    contribution_id: str,
    req: ContributionReviewRequest,
    request: Request,
    admin: dict[str, Any] = Depends(require_roles("admin")),
) -> dict[str, Any]:
    ensure_auth_db()
    decision = req.decision.strip().upper()
    if decision not in ("APPROVED", "REJECTED", "FLAGGED"):
        raise HTTPException(status_code=422, detail="decision must be APPROVED, REJECTED, or FLAGGED.")
    admin_uid = admin.get("user_id")
    now_ts = _now_iso()

    with _connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        c_row = conn.execute("SELECT * FROM contributions WHERE contribution_id = ?", (contribution_id,)).fetchone()
        if not c_row:
            conn.rollback()
            raise HTTPException(status_code=404, detail="Contribution not found.")
        contrib_uid = int(c_row["contributor_id"])
        if admin_uid is not None and int(admin_uid) == contrib_uid:
            conn.rollback()
            raise HTTPException(status_code=403, detail="Contributors/Admins cannot verify their own submissions.")

        conn.execute(
            "UPDATE contributions SET verification_status = ? WHERE contribution_id = ?",
            (decision, contribution_id),
        )
        rev_id = f"rev_{uuid.uuid4().hex[:12]}"
        conn.execute(
            "INSERT INTO contribution_reviews (review_id, contribution_id, admin_id, decision, remarks, reviewed_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (rev_id, contribution_id, admin_uid or 0, decision, req.remarks.strip(), now_ts),
        )
        if decision == "APPROVED":
            conn.execute(
                "UPDATE users SET verified_contributions_count = verified_contributions_count + 1 WHERE id = ?",
                (contrib_uid,),
            )
            u_after = conn.execute("SELECT verified_contributions_count FROM users WHERE id = ?", (contrib_uid,)).fetchone()
            if u_after and int(u_after["verified_contributions_count"]) >= CONTRIBUTOR_PROBATION_COUNT:
                conn.execute(
                    "UPDATE users SET contributor_probation = 0, contributor_status = 'trusted' WHERE id = ?",
                    (contrib_uid,),
                )
            _create_notification(
                conn,
                contrib_uid,
                "Contribution Verified & Published",
                f"Your {c_row['contribution_type'].replace('_', ' ')} report was approved by Admin.",
                "approved",
            )
        elif decision == "FLAGGED":
            conn.execute("UPDATE users SET warning_count = warning_count + 1 WHERE id = ?", (contrib_uid,))
            _create_notification(
                conn,
                contrib_uid,
                "Contribution Flagged",
                f"Your report was flagged: {req.remarks.strip() or 'Please ensure accurate location and details.'}",
                "warning",
            )
        else:
            _create_notification(
                conn,
                contrib_uid,
                "Contribution Not Approved",
                f"Your report was rejected: {req.remarks.strip() or 'Insufficient verification details.'}",
                "rejected",
            )
        conn.commit()

    log_audit(
        admin["email"],
        admin["role"],
        f"CONTRIBUTION_{decision}",
        contribution_id,
        ip=client_ip(request),
        target_type="contribution",
        details={"remarks": req.remarks},
    )
    return {"status": decision, "contribution_id": contribution_id, "reviewed_at": now_ts}


@contributor_router.get("/admin/audit-logs")
def admin_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    _: dict[str, Any] = Depends(require_roles("admin")),
) -> dict[str, Any]:
    return {"logs": get_audit_logs(limit=limit)}


# ---------------------------------------------------------------------------
# In-App Notifications
# ---------------------------------------------------------------------------

@contributor_router.get("/notifications")
def list_notifications(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    ensure_auth_db()
    uid = user.get("user_id")
    if not uid:
        return {"unread_count": 0, "notifications": []}
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM notifications WHERE user_id = ? ORDER BY created_at DESC LIMIT 30",
            (uid,),
        ).fetchall()
    notifs = [{**dict(r), "is_read": bool(r["is_read"])} for r in rows]
    unread = sum(1 for n in notifs if not n["is_read"])
    return {"unread_count": unread, "notifications": notifs}


@contributor_router.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    ensure_auth_db()
    uid = user.get("user_id")
    if not uid:
        return {"status": "ok"}
    with _connect() as conn:
        conn.execute(
            "UPDATE notifications SET is_read = 1 WHERE notification_id = ? AND user_id = ?",
            (notification_id, uid),
        )
        conn.commit()
    return {"status": "ok", "notification_id": notification_id}

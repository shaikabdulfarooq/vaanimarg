"""Exotel HTTP webhook, dynamic Voicebot URL, and Passthru applet handlers."""

from __future__ import annotations

from typing import Any, Optional

import httpx

from app.config import Settings, get_settings
from app.telephony.call_session import OPENING_GREETING, SessionManager, SessionStage


def verify_exotel_webhook_secret(
    provided_secret: Optional[str],
    settings: Optional[Settings] = None,
) -> bool:
    """Validate optional shared webhook secret when EXOTEL_WEBHOOK_SECRET is set."""
    cfg = settings or get_settings()
    expected = cfg.exotel_webhook_secret.strip()
    if not expected:
        return True
    return bool(provided_secret and provided_secret.strip() == expected)


def build_exotel_urls(
    settings: Optional[Settings] = None,
    fallback_host: str = "127.0.0.1:8000",
) -> dict[str, str]:
    """Build HTTP webhook and WSS AgentStream URLs for Exotel App Bazaar flows."""
    cfg = settings or get_settings()
    raw_base = cfg.public_base_url.strip().rstrip("/")
    if raw_base:
        http_base = raw_base
        ws_base = (
            raw_base.replace("https://", "wss://", 1)
            .replace("http://", "ws://", 1)
        )
    else:
        http_base = f"http://{fallback_host}"
        ws_base = f"ws://{fallback_host}"

    return {
        "incoming_webhook": f"{http_base}/api/v1/telephony/exotel/incoming",
        "voicebot_dynamic_url": f"{http_base}/api/v1/telephony/exotel/voicebot-url",
        "voicebot_websocket": f"{ws_base}/ws/exotel/stream",
        "passthru_transfer_webhook": f"{http_base}/api/v1/telephony/exotel/passthru",
        "status_callback": f"{http_base}/api/v1/telephony/exotel/status",
    }


def handle_incoming_exotel_call(
    call_sid: str,
    caller_from: str,
    call_to: str,
    manager: SessionManager,
    settings: Optional[Settings] = None,
) -> dict[str, Any]:
    """Register/retrieve a session for an incoming Exotel call."""
    session = manager.create_session(
        channel="exotel",
        call_sid=call_sid,
        caller_number=caller_from,
    )
    urls = build_exotel_urls(settings=settings)
    return {
        "status": "accepted",
        "call_sid": call_sid,
        "from": caller_from,
        "to": call_to,
        "session_id": session.session_id,
        "selected_language": session.selected_language_code,
        "stage": session.stage.value,
        "initial_greeting": OPENING_GREETING,
        "websocket_path": "/ws/exotel/stream",
        "websocket_url": urls["voicebot_websocket"],
    }


def decide_exotel_passthru_transfer(
    call_sid: str,
    manager: SessionManager,
) -> tuple[int, dict[str, Any]]:
    """Return HTTP 200 (route to human Connect applet) or HTTP 302 (end call)."""
    session = manager.get_session_by_call_sid(call_sid)
    if session is None:
        return 302, {"transfer": False, "reason": "No active session for CallSid"}

    if session.stage == SessionStage.NEEDS_HUMAN_HELP:
        settings = get_settings()
        return 200, {
            "transfer": True,
            "session_id": session.session_id,
            "selected_language": session.selected_language_code,
            "reason": session.handoff_reason or "Caller needs human support",
            "target_agent_number_configured": bool(
                settings.exotel_agent_transfer_number.strip()
            ),
        }

    return 302, {
        "transfer": False,
        "session_id": session.session_id,
        "stage": session.stage.value,
    }


def check_exotel_account_capabilities(settings: Settings | None = None) -> dict[str, Any]:
    """Verify Exotel credentials and report missing flow/public-URL configuration."""
    cfg = settings or get_settings()
    urls = build_exotel_urls(settings=cfg)

    if not cfg.exotel_configured:
        return {
            "configured": False,
            "verified": False,
            "public_base_url_configured": bool(cfg.public_base_url.strip()),
            "webhook_secret_configured": bool(cfg.exotel_webhook_secret.strip()),
            "urls": urls,
            "note": (
                "Exotel credentials are not set in .env (EXOTEL_ACCOUNT_SID, "
                "EXOTEL_API_KEY, EXOTEL_API_TOKEN)."
            ),
        }

    calls_url = (
        f"https://{cfg.exotel_subdomain}/v1/Accounts/{cfg.exotel_account_sid}/Calls.json"
    )
    numbers_url = (
        f"https://{cfg.exotel_subdomain}/v1/Accounts/{cfg.exotel_account_sid}/IncomingPhoneNumbers.json"
    )
    try:
        with httpx.Client(timeout=10.0) as client:
            calls_resp = client.get(
                calls_url,
                auth=(cfg.exotel_api_key, cfg.exotel_api_token),
                params={"PageSize": 1},
            )
            nums_resp = client.get(
                numbers_url,
                auth=(cfg.exotel_api_key, cfg.exotel_api_token),
            )
            exophones: list[str] = []
            exophone_voice_urls: dict[str, str] = {}
            if nums_resp.status_code == 200:
                payload = nums_resp.json()
                raw_nums = payload.get("IncomingPhoneNumbers")
                if raw_nums is None and isinstance(payload.get("IncomingPhoneNumber"), dict):
                    raw_nums = [payload["IncomingPhoneNumber"]]
                elif isinstance(raw_nums, dict):
                    raw_nums = [raw_nums]
                if isinstance(raw_nums, list):
                    for item in raw_nums:
                        if not isinstance(item, dict):
                            continue
                        phone = str(item.get("PhoneNumber") or "").strip()
                        if phone:
                            exophones.append(phone)
                            exophone_voice_urls[phone] = str(item.get("VoiceUrl") or "")

            return {
                "configured": True,
                "verified": calls_resp.status_code == 200,
                "http_status": calls_resp.status_code,
                "account_sid": cfg.exotel_account_sid,
                "caller_id_configured": bool(cfg.exotel_caller_id.strip()),
                "agent_transfer_number_configured": bool(
                    cfg.exotel_agent_transfer_number.strip()
                ),
                "public_base_url_configured": bool(cfg.public_base_url.strip()),
                "webhook_secret_configured": bool(cfg.exotel_webhook_secret.strip()),
                "rest_exophones_found": len(exophones),
                "exophones": exophones,
                "exophone_voice_urls": exophone_voice_urls,
                "urls": urls,
                "note": (
                    "REST API reachable. Confirm with Exotel support/dashboard that "
                    "the Voicebot (AgentStream) applet is enabled on your plan and "
                    "attach a public HTTPS/WSS URL (PUBLIC_BASE_URL)."
                ),
            }
    except Exception as exc:
        return {
            "configured": True,
            "verified": False,
            "public_base_url_configured": bool(cfg.public_base_url.strip()),
            "webhook_secret_configured": bool(cfg.exotel_webhook_secret.strip()),
            "urls": urls,
            "error": str(exc),
        }

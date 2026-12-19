"""Human customer-care agent dashboard API & HTML view (Phase 7)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from app.telephony.call_transfer import EscalationService, HandoffTicketView

router = APIRouter(tags=["Agent Dashboard"])
_TEMPLATE_PATH = (
    Path(__file__).resolve().parent.parent / "templates" / "dashboard.html"
)


class ResolveTicketRequest(BaseModel):
    assigned_agent: str = Field(default="agent_1", min_length=1, max_length=64)
    agent_notes: str = Field(default="", max_length=1000)
    status: str = Field(default="resolved", description="open | claimed | resolved")


@router.get(
    "/dashboard",
    response_class=HTMLResponse,
    summary="Human customer-care agent dashboard UI",
)
def agent_dashboard_ui() -> HTMLResponse:
    if not _TEMPLATE_PATH.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dashboard template missing.",
        )
    return HTMLResponse(content=_TEMPLATE_PATH.read_text(encoding="utf-8"))


@router.get(
    "/api/v1/dashboard/tickets",
    response_model=list[HandoffTicketView],
    summary="List human handoff tickets for customer-care agents",
)
def list_handoff_tickets(
    status_filter: Optional[str] = Query(
        default=None, description="Filter by status: open | claimed | resolved"
    ),
) -> list[HandoffTicketView]:
    service = EscalationService()
    return service.list_tickets(status_filter=status_filter)


@router.post(
    "/api/v1/dashboard/tickets/{session_id}/resolve",
    response_model=HandoffTicketView,
    summary="Claim or resolve an escalated call ticket",
)
def update_handoff_ticket(
    session_id: str,
    payload: ResolveTicketRequest,
) -> HandoffTicketView:
    service = EscalationService()
    updated = service.resolve_ticket(
        session_id=session_id,
        assigned_agent=payload.assigned_agent,
        agent_notes=payload.agent_notes,
        new_status=payload.status,
    )
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Handoff ticket for session '{session_id}' not found.",
        )
    return updated

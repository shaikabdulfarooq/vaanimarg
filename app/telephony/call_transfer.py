"""Human customer-care escalation & call transfer persistence."""

from __future__ import annotations

import json
from typing import Any, Optional

from pydantic import BaseModel

from app.database.db import SessionLocal, init_db
from app.database.models import CallRecord, HandoffTicket


class HandoffTicketView(BaseModel):
    """Serializable view of a customer-care escalation for the Agent Dashboard."""

    session_id: str
    call_sid: str = ""
    caller_number: str = ""
    selected_language: str = "unknown"
    unresolved_origin: str = ""
    unresolved_destination: str = ""
    handoff_reason: str = ""
    history: list[dict[str, Any]]
    status: str = "open"
    assigned_agent: str = ""
    agent_notes: str = ""


class EscalationService:
    """Creates, updates, and resolves human support handoff tickets."""

    def __init__(self) -> None:
        init_db()

    def sync_call_record(
        self,
        session_id: str,
        channel: str,
        stage: str,
        selected_language: str,
        history: list[dict[str, Any]],
        travel_slots: dict[str, Any],
        call_sid: str = "",
        caller_number: str = "",
    ) -> None:
        with SessionLocal() as db:
            record = (
                db.query(CallRecord)
                .filter(CallRecord.session_id == session_id)
                .first()
            )
            if record is None:
                record = CallRecord(
                    session_id=session_id,
                    call_sid=call_sid,
                    caller_number=caller_number,
                    channel=channel,
                )
                db.add(record)

            record.call_sid = call_sid or record.call_sid
            record.caller_number = caller_number or record.caller_number
            record.selected_language = selected_language or record.selected_language
            record.stage = stage
            record.history_json = json.dumps(history, ensure_ascii=False, default=str)
            record.travel_slots_json = json.dumps(travel_slots, ensure_ascii=False, default=str)
            db.commit()

    def create_or_update_handoff(
        self,
        session_id: str,
        selected_language: str,
        history: list[dict[str, Any]],
        unresolved_origin: str = "",
        unresolved_destination: str = "",
        reason: str = "Caller requested human support",
        call_sid: str = "",
        caller_number: str = "",
    ) -> HandoffTicketView:
        with SessionLocal() as db:
            ticket = (
                db.query(HandoffTicket)
                .filter(HandoffTicket.session_id == session_id)
                .first()
            )
            if ticket is None:
                ticket = HandoffTicket(session_id=session_id)
                db.add(ticket)

            ticket.call_sid = call_sid or ticket.call_sid
            ticket.caller_number = caller_number or ticket.caller_number
            ticket.selected_language = selected_language or "unknown"
            ticket.unresolved_origin = unresolved_origin or ""
            ticket.unresolved_destination = unresolved_destination or ""
            ticket.handoff_reason = reason
            ticket.history_json = json.dumps(history, ensure_ascii=False, default=str)
            if ticket.status == "resolved":
                ticket.status = "open"
            db.commit()
            db.refresh(ticket)
            return self._to_view(ticket)

    def list_tickets(self, status_filter: Optional[str] = None) -> list[HandoffTicketView]:
        with SessionLocal() as db:
            query = db.query(HandoffTicket).order_by(HandoffTicket.updated_at.desc())
            if status_filter:
                query = query.filter(HandoffTicket.status == status_filter)
            return [self._to_view(row) for row in query.all()]

    def get_ticket(self, session_id: str) -> Optional[HandoffTicketView]:
        with SessionLocal() as db:
            row = (
                db.query(HandoffTicket)
                .filter(HandoffTicket.session_id == session_id)
                .first()
            )
            return self._to_view(row) if row else None

    def resolve_ticket(
        self,
        session_id: str,
        assigned_agent: str = "agent_1",
        agent_notes: str = "",
        new_status: str = "resolved",
    ) -> Optional[HandoffTicketView]:
        with SessionLocal() as db:
            row = (
                db.query(HandoffTicket)
                .filter(HandoffTicket.session_id == session_id)
                .first()
            )
            if row is None:
                return None
            row.status = new_status
            row.assigned_agent = assigned_agent
            row.agent_notes = agent_notes
            db.commit()
            db.refresh(row)
            return self._to_view(row)

    @staticmethod
    def _to_view(row: HandoffTicket) -> HandoffTicketView:
        try:
            history = json.loads(row.history_json or "[]")
        except Exception:
            history = []
        return HandoffTicketView(
            session_id=row.session_id,
            call_sid=row.call_sid,
            caller_number=row.caller_number,
            selected_language=row.selected_language,
            unresolved_origin=row.unresolved_origin,
            unresolved_destination=row.unresolved_destination,
            handoff_reason=row.handoff_reason,
            history=history,
            status=row.status,
            assigned_agent=row.assigned_agent,
            agent_notes=row.agent_notes,
        )

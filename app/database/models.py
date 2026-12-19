"""ORM models for call history and human customer-care handoff tickets."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CallRecord(Base):
    """Stores call session metadata and final state."""

    __tablename__ = "call_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    call_sid: Mapped[str] = mapped_column(String(128), default="", index=True)
    caller_number: Mapped[str] = mapped_column(String(32), default="")
    channel: Mapped[str] = mapped_column(String(32), default="simulated")
    selected_language: Mapped[str] = mapped_column(String(16), default="")
    stage: Mapped[str] = mapped_column(String(64), default="awaiting_language")
    history_json: Mapped[str] = mapped_column(Text, default="[]")
    travel_slots_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )


class HandoffTicket(Base):
    """Human customer-care escalation record shown on the Agent Dashboard."""

    __tablename__ = "handoff_tickets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    call_sid: Mapped[str] = mapped_column(String(128), default="", index=True)
    caller_number: Mapped[str] = mapped_column(String(32), default="")
    selected_language: Mapped[str] = mapped_column(String(32), default="unknown")
    unresolved_origin: Mapped[str] = mapped_column(String(255), default="")
    unresolved_destination: Mapped[str] = mapped_column(String(255), default="")
    handoff_reason: Mapped[str] = mapped_column(String(255), default="")
    history_json: Mapped[str] = mapped_column(Text, default="[]")
    status: Mapped[str] = mapped_column(String(32), default="open", index=True)
    assigned_agent: Mapped[str] = mapped_column(String(64), default="")
    agent_notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

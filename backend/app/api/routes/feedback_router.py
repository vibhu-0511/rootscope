"""Phase 8 — Feedback collection and document signal amplification.

Routes
------
POST /api/messages/{message_id}/feedback   submit thumbs-up/down
GET  /api/messages/{message_id}/feedback   get feedback for a message
"""
from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select, update

from app.api.deps import CurrentUser, CurrentWorkspace, DBSession
from app.models.feedback import DocumentFeedbackSignal, Feedback
from app.models.message import Message
from app.models.document import Document

router = APIRouter()

BOOST_POSITIVE = 0.05
BOOST_NEGATIVE = -0.10
BOOST_CLAMP_MIN = -1.0
BOOST_CLAMP_MAX = 1.0


class FeedbackCreate(BaseModel):
    rating: Literal[1, -1] = Field(..., description="1 = thumbs up, -1 = thumbs down")
    comment: str | None = None


class FeedbackOut(BaseModel):
    id: uuid.UUID
    message_id: uuid.UUID
    rating: int
    comment: str | None
    created_at: str


@router.post(
    "/messages/{message_id}/feedback",
    response_model=FeedbackOut,
    status_code=status.HTTP_201_CREATED,
)
async def submit_feedback(
    message_id: uuid.UUID,
    payload: FeedbackCreate,
    workspace_and_membership: CurrentWorkspace,
    user: CurrentUser,
    db: DBSession,
) -> FeedbackOut:
    """Record user feedback and update cited document boost scores."""
    workspace, _ = workspace_and_membership

    # Verify message belongs to this workspace
    msg = await db.scalar(select(Message).where(Message.id == message_id))
    if msg is None:
        raise HTTPException(status_code=404, detail="Message not found")

    # Create feedback record
    fb = Feedback(
        workspace_id=workspace.id,
        message_id=message_id,
        user_id=user.id,
        rating=payload.rating,
        comment=payload.comment,
    )
    db.add(fb)
    await db.flush()

    # Boost cited documents
    sources: list[dict] = msg.sources or []
    signal_delta = BOOST_POSITIVE if payload.rating == 1 else BOOST_NEGATIVE

    for src in sources:
        doc_id_str = src.get("doc_id")
        if not doc_id_str:
            continue
        try:
            doc_id = uuid.UUID(doc_id_str)
        except ValueError:
            continue

        doc = await db.scalar(select(Document).where(Document.id == doc_id))
        if doc is None:
            continue

        current_boost = getattr(doc, "boost_score", 0.0) or 0.0
        new_boost = max(BOOST_CLAMP_MIN, min(BOOST_CLAMP_MAX, current_boost + signal_delta))
        doc.boost_score = new_boost

        signal = DocumentFeedbackSignal(
            document_id=doc_id,
            feedback_id=fb.id,
            signal=signal_delta,
        )
        db.add(signal)

    await db.commit()
    await db.refresh(fb)

    return FeedbackOut(
        id=fb.id,
        message_id=fb.message_id,
        rating=fb.rating,
        comment=fb.comment,
        created_at=fb.created_at.isoformat(),
    )


@router.get("/messages/{message_id}/feedback", response_model=list[FeedbackOut])
async def get_message_feedback(
    message_id: uuid.UUID,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> list[FeedbackOut]:
    workspace, _ = workspace_and_membership
    rows = await db.scalars(
        select(Feedback).where(
            Feedback.message_id == message_id,
            Feedback.workspace_id == workspace.id,
        )
    )
    return [
        FeedbackOut(
            id=f.id,
            message_id=f.message_id,
            rating=f.rating,
            comment=f.comment,
            created_at=f.created_at.isoformat(),
        )
        for f in rows.all()
    ]

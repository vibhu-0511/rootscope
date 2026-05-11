"""Phase 6 — Multi-turn conversation management.

Routes
------
GET    /api/conversations                 list user's conversations
POST   /api/conversations                 create conversation
GET    /api/conversations/{id}            get conversation + messages
DELETE /api/conversations/{id}            delete conversation
PATCH  /api/conversations/{id}/title      rename conversation
POST   /api/conversations/{id}/messages   append a message (internal use)
"""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update

from app.api.deps import CurrentUser, CurrentWorkspace, DBSession
from app.models import Workspace, WorkspaceMember
from app.models.conversation import Conversation
from app.models.message import Message
from app.schemas.conversation import (
    ConversationCreate,
    ConversationOut,
    ConversationTitleUpdate,
    MessageCreate,
    MessageOut,
)

router = APIRouter()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _get_conversation_or_404(
    conv_id: uuid.UUID,
    workspace_id: uuid.UUID,
    db: DBSession,
) -> Conversation:
    conv = await db.scalar(
        select(Conversation).where(
            Conversation.id == conv_id,
            Conversation.workspace_id == workspace_id,
        )
    )
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conv


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("", response_model=list[ConversationOut])
async def list_conversations(
    workspace_and_membership: CurrentWorkspace,
    user: CurrentUser,
    db: DBSession,
) -> list[ConversationOut]:
    workspace, _ = workspace_and_membership
    rows = await db.scalars(
        select(Conversation)
        .where(
            Conversation.workspace_id == workspace.id,
            Conversation.user_id == user.id,
        )
        .order_by(Conversation.updated_at.desc())
        .limit(100)
    )
    return [ConversationOut.model_validate(c) for c in rows.all()]


@router.post("", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: ConversationCreate,
    workspace_and_membership: CurrentWorkspace,
    user: CurrentUser,
    db: DBSession,
) -> ConversationOut:
    workspace, _ = workspace_and_membership
    conv = Conversation(
        workspace_id=workspace.id,
        user_id=user.id,
        title=payload.title,
    )
    db.add(conv)
    await db.commit()
    await db.refresh(conv)
    return ConversationOut.model_validate(conv)


@router.get("/{conversation_id}", response_model=ConversationOut)
async def get_conversation(
    conversation_id: uuid.UUID,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> ConversationOut:
    workspace, _ = workspace_and_membership
    conv = await _get_conversation_or_404(conversation_id, workspace.id, db)

    msgs = await db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.asc())
    )
    out = ConversationOut.model_validate(conv)
    out.messages = [MessageOut.model_validate(m) for m in msgs.all()]
    return out


@router.delete("/{conversation_id}")
async def delete_conversation(
    conversation_id: uuid.UUID,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> dict:
    workspace, _ = workspace_and_membership
    conv = await _get_conversation_or_404(conversation_id, workspace.id, db)
    await db.delete(conv)
    await db.commit()
    return {"deleted": True}


@router.patch("/{conversation_id}/title", response_model=ConversationOut)
async def rename_conversation(
    conversation_id: uuid.UUID,
    payload: ConversationTitleUpdate,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> ConversationOut:
    workspace, _ = workspace_and_membership
    conv = await _get_conversation_or_404(conversation_id, workspace.id, db)
    conv.title = payload.title
    await db.commit()
    await db.refresh(conv)
    return ConversationOut.model_validate(conv)


@router.post(
    "/{conversation_id}/messages",
    response_model=MessageOut,
    status_code=status.HTTP_201_CREATED,
)
async def append_message(
    conversation_id: uuid.UUID,
    payload: MessageCreate,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> MessageOut:
    workspace, _ = workspace_and_membership
    await _get_conversation_or_404(conversation_id, workspace.id, db)
    msg = Message(
        conversation_id=conversation_id,
        role=payload.role,
        content=payload.content,
        sources=payload.sources,
    )
    db.add(msg)
    await db.commit()
    await db.refresh(msg)
    return MessageOut.model_validate(msg)


# Suppress unused-import warning
_ = Annotated, Depends, Workspace, WorkspaceMember

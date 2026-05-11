from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import CurrentUser, CurrentWorkspace, DBSession
from app.models import User, Workspace, WorkspaceMember
from app.models.enums import WorkspaceRole
from app.schemas.workspace import (
    ProviderSettingsUpdate,
    WorkspaceCreate,
    WorkspaceMemberInvite,
    WorkspaceMemberOut,
    WorkspaceOut,
)

router = APIRouter()


@router.get("", response_model=list[WorkspaceOut])
async def list_my_workspaces(user: CurrentUser, db: DBSession) -> list[WorkspaceOut]:
    rows = await db.execute(
        select(Workspace, WorkspaceMember.role)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
        .where(WorkspaceMember.user_id == user.id)
        .order_by(Workspace.created_at.desc())
    )
    out: list[WorkspaceOut] = []
    for ws, role in rows.all():
        item = WorkspaceOut.model_validate(ws)
        item.role = role
        out.append(item)
    return out


@router.post("", response_model=WorkspaceOut, status_code=status.HTTP_201_CREATED)
async def create_workspace(
    payload: WorkspaceCreate, user: CurrentUser, db: DBSession
) -> WorkspaceOut:
    workspace = Workspace(
        name=payload.name,
        slug=payload.slug,
        owner_email=user.email,
    )
    db.add(workspace)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Slug is already taken") from None

    db.add(
        WorkspaceMember(
            workspace_id=workspace.id,
            user_id=user.id,
            role=WorkspaceRole.OWNER.value,
        )
    )
    await db.commit()
    await db.refresh(workspace)

    out = WorkspaceOut.model_validate(workspace)
    out.role = WorkspaceRole.OWNER.value
    return out


@router.get("/{workspace_id}", response_model=WorkspaceOut)
async def get_workspace(
    workspace_id: uuid.UUID,
    user: CurrentUser,
    db: DBSession,
) -> WorkspaceOut:
    membership = await db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user.id,
        )
    )
    if membership is None:
        raise HTTPException(status_code=403, detail="Not a member of this workspace")

    workspace = await db.scalar(select(Workspace).where(Workspace.id == workspace_id))
    if workspace is None:
        raise HTTPException(status_code=404, detail="Workspace not found")

    out = WorkspaceOut.model_validate(workspace)
    out.role = membership.role
    return out


@router.get("/{workspace_id}/members", response_model=list[WorkspaceMemberOut])
async def list_members(
    workspace_id: uuid.UUID,
    user: CurrentUser,
    db: DBSession,
) -> list[WorkspaceMemberOut]:
    membership = await db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user.id,
        )
    )
    if membership is None:
        raise HTTPException(status_code=403, detail="Not a member of this workspace")

    rows = await db.execute(
        select(WorkspaceMember, User)
        .join(User, User.id == WorkspaceMember.user_id)
        .where(WorkspaceMember.workspace_id == workspace_id)
        .order_by(WorkspaceMember.created_at.asc())
    )
    return [
        WorkspaceMemberOut(
            user_id=u.id,
            email=u.email,
            name=u.name,
            role=m.role,
            created_at=m.created_at,
        )
        for m, u in rows.all()
    ]


@router.post(
    "/{workspace_id}/members",
    response_model=WorkspaceMemberOut,
    status_code=status.HTTP_201_CREATED,
)
async def invite_member(
    workspace_id: uuid.UUID,
    payload: WorkspaceMemberInvite,
    user: CurrentUser,
    db: DBSession,
) -> WorkspaceMemberOut:
    """Add an existing RootScope user as a workspace member.

    A real invite-by-email flow (token + acceptance) lands in Phase 18; this just
    binds an existing account to the workspace.
    """
    membership = await db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user.id,
        )
    )
    if membership is None or membership.role not in (
        WorkspaceRole.OWNER.value,
        WorkspaceRole.ADMIN.value,
    ):
        raise HTTPException(status_code=403, detail="Only OWNER/ADMIN can invite members")

    invitee = await db.scalar(select(User).where(User.email == payload.email))
    if invitee is None:
        raise HTTPException(
            status_code=404, detail="No RootScope account exists for that email yet"
        )

    existing = await db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == invitee.id,
        )
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="User is already a member")

    new_member = WorkspaceMember(
        workspace_id=workspace_id,
        user_id=invitee.id,
        role=payload.role,
    )
    db.add(new_member)
    await db.commit()
    await db.refresh(new_member)

    return WorkspaceMemberOut(
        user_id=invitee.id,
        email=invitee.email,
        name=invitee.name,
        role=new_member.role,
        created_at=new_member.created_at,
    )


@router.patch("/current/providers", response_model=WorkspaceOut)
async def update_provider_settings(
    payload: ProviderSettingsUpdate,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> WorkspaceOut:
    """Update LLM/embedding/reranker provider selection for the current workspace."""
    workspace, membership = workspace_and_membership
    if membership.role not in (WorkspaceRole.OWNER.value, WorkspaceRole.ADMIN.value):
        raise HTTPException(status_code=403, detail="OWNER or ADMIN required")

    if payload.llm_provider is not None:
        workspace.llm_provider = payload.llm_provider
    if payload.embedding_provider is not None:
        workspace.embedding_provider = payload.embedding_provider
    if payload.reranker_provider is not None:
        workspace.reranker_provider = payload.reranker_provider

    await db.commit()
    await db.refresh(workspace)
    out = WorkspaceOut.model_validate(workspace)
    out.role = membership.role
    return out


@router.get("/current/info", response_model=WorkspaceOut)
async def current_workspace_info(
    workspace_and_membership: CurrentWorkspace,
) -> WorkspaceOut:
    """Sanity check that X-Workspace-Id resolves to a valid workspace for the caller."""
    workspace, membership = workspace_and_membership
    out = WorkspaceOut.model_validate(workspace)
    out.role = membership.role
    return out


# Suppress unused-import warning for Depends (re-exported via deps.py decorators).
_ = Annotated, Depends

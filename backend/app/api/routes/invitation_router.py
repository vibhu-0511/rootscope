"""Workspace invitation endpoints (Phase 18).

Flow:
  POST /api/invitations          — admin sends invite (creates token, emails link)
  GET  /api/invitations          — list pending invitations for workspace
  DELETE /api/invitations/{id}   — revoke invitation
  POST /api/invitations/accept   — invited user accepts via token → joins workspace
  PATCH /api/invitations/members/{user_id}/role — change member role
  DELETE /api/invitations/members/{user_id}     — remove member from workspace
"""
from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timedelta, timezone

import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentUser, CurrentWorkspace, get_db
from app.models import User, Workspace, WorkspaceMember, WorkspaceInvitation

log = structlog.get_logger(__name__)
router = APIRouter()

_INVITE_TTL_DAYS = 7


# ─── Schemas ──────────────────────────────────────────────────────────────────

class InviteCreate(BaseModel):
    email: EmailStr
    role: str = "MEMBER"


class InviteOut(BaseModel):
    id: str
    email: str
    role: str
    expires_at: datetime
    created_at: datetime
    accepted: bool


class AcceptInvite(BaseModel):
    token: str


class RoleUpdate(BaseModel):
    role: str


class MemberOut(BaseModel):
    user_id: str
    email: str
    name: str | None
    role: str
    joined_at: datetime


# ─── Invitation CRUD ──────────────────────────────────────────────────────────

@router.post("", response_model=InviteOut, status_code=status.HTTP_201_CREATED)
async def create_invitation(
    body: InviteCreate,
    workspace_and_member: CurrentWorkspace,
    user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    """Create and return an invitation (admin/owner only)."""
    workspace, membership = workspace_and_member
    _require_admin(membership)

    # Check not already a member
    existing_user = await db.scalar(select(User).where(User.email == body.email))
    if existing_user:
        already = await db.scalar(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace.id,
                WorkspaceMember.user_id == existing_user.id,
            )
        )
        if already:
            raise HTTPException(status_code=409, detail="User is already a member")

    token = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + timedelta(days=_INVITE_TTL_DAYS)

    inv = WorkspaceInvitation(
        id=uuid.uuid4(),
        workspace_id=workspace.id,
        invited_by_id=user.id,
        email=str(body.email),
        role=body.role.upper(),
        token=token,
        accepted=False,
        expires_at=expires,
    )
    db.add(inv)
    await db.commit()
    await db.refresh(inv)

    # TODO: send email with invite link (Phase 20 email service)
    log.info(
        "invitation.created",
        workspace_id=str(workspace.id),
        email=body.email,
        token=token,
    )

    return _inv_out(inv)


@router.get("", response_model=list[InviteOut])
async def list_invitations(
    workspace_and_member: CurrentWorkspace,
    db: AsyncSession = Depends(get_db),
):
    workspace, membership = workspace_and_member
    _require_admin(membership)

    result = await db.execute(
        select(WorkspaceInvitation).where(
            WorkspaceInvitation.workspace_id == workspace.id,
            WorkspaceInvitation.accepted == False,  # noqa: E712
        )
    )
    return [_inv_out(i) for i in result.scalars().all()]


@router.delete("/{invitation_id}")
async def revoke_invitation(
    invitation_id: uuid.UUID,
    workspace_and_member: CurrentWorkspace,
    db: AsyncSession = Depends(get_db),
) -> dict:
    workspace, membership = workspace_and_member
    _require_admin(membership)
    await db.execute(
        delete(WorkspaceInvitation).where(
            WorkspaceInvitation.id == invitation_id,
            WorkspaceInvitation.workspace_id == workspace.id,
        )
    )
    await db.commit()
    return {"deleted": True}


@router.post("/accept", status_code=status.HTTP_200_OK)
async def accept_invitation(
    body: AcceptInvite,
    user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    """Accept an invitation token — add calling user to workspace."""
    inv = await db.scalar(
        select(WorkspaceInvitation).where(WorkspaceInvitation.token == body.token)
    )
    if not inv:
        raise HTTPException(status_code=404, detail="Invitation not found")
    if inv.accepted:
        raise HTTPException(status_code=409, detail="Invitation already accepted")
    if inv.expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=410, detail="Invitation expired")
    if inv.email != user.email:
        raise HTTPException(status_code=403, detail="Invitation is for a different email address")

    # Add member
    already = await db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == inv.workspace_id,
            WorkspaceMember.user_id == user.id,
        )
    )
    if not already:
        db.add(
            WorkspaceMember(
                workspace_id=inv.workspace_id,
                user_id=user.id,
                role=inv.role,
            )
        )

    inv.accepted = True
    await db.commit()
    return {"workspace_id": str(inv.workspace_id), "role": inv.role}


# ─── Member management ────────────────────────────────────────────────────────

@router.get("/members", response_model=list[MemberOut])
async def list_members(
    workspace_and_member: CurrentWorkspace,
    db: AsyncSession = Depends(get_db),
):
    workspace, _ = workspace_and_member
    result = await db.execute(
        select(WorkspaceMember, User)
        .join(User, User.id == WorkspaceMember.user_id)
        .where(WorkspaceMember.workspace_id == workspace.id)
    )
    return [
        MemberOut(
            user_id=str(m.user_id),
            email=u.email,
            name=u.name,
            role=m.role,
            joined_at=m.created_at,
        )
        for m, u in result.all()
    ]


@router.patch("/members/{user_id}/role", response_model=MemberOut)
async def update_member_role(
    user_id: uuid.UUID,
    body: RoleUpdate,
    workspace_and_member: CurrentWorkspace,
    db: AsyncSession = Depends(get_db),
):
    workspace, membership = workspace_and_member
    _require_admin(membership)

    m = await db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace.id,
            WorkspaceMember.user_id == user_id,
        )
    )
    if not m:
        raise HTTPException(status_code=404, detail="Member not found")

    m.role = body.role.upper()
    await db.commit()
    await db.refresh(m)

    u = await db.scalar(select(User).where(User.id == user_id))
    return MemberOut(
        user_id=str(m.user_id),
        email=u.email,
        name=u.name,
        role=m.role,
        joined_at=m.created_at,
    )


@router.delete("/members/{user_id}")
async def remove_member(
    user_id: uuid.UUID,
    workspace_and_member: CurrentWorkspace,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
) -> dict:
    workspace, membership = workspace_and_member
    _require_admin(membership)

    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot remove yourself")

    await db.execute(
        delete(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace.id,
            WorkspaceMember.user_id == user_id,
        )
    )
    await db.commit()
    return {"deleted": True}


# ─── helpers ──────────────────────────────────────────────────────────────────

def _require_admin(membership: WorkspaceMember) -> None:
    if membership.role not in ("ADMIN", "OWNER"):
        raise HTTPException(status_code=403, detail="Admin role required")


def _inv_out(inv: WorkspaceInvitation) -> InviteOut:
    return InviteOut(
        id=str(inv.id),
        email=inv.email,
        role=inv.role,
        expires_at=inv.expires_at,
        created_at=inv.created_at,
        accepted=inv.accepted,
    )

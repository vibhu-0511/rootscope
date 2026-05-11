"""Common FastAPI dependencies: DB session, current user, current workspace."""

from __future__ import annotations

import uuid
from typing import Annotated

import jwt
from fastapi import Cookie, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import decode_token
from app.core.rls import activate_rls
from app.db.postgres import get_db
from app.models import User, Workspace, WorkspaceMember

DBSession = Annotated[AsyncSession, Depends(get_db)]


async def get_current_user(
    db: DBSession,
    access_token: Annotated[str | None, Cookie()] = None,
) -> User:
    if not access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )
    try:
        payload = decode_token(access_token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Session expired — please log in again") from None
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid session") from None

    if payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="Wrong token type")

    user_id_raw = payload.get("sub")
    if not user_id_raw:
        raise HTTPException(status_code=401, detail="Invalid token payload")
    try:
        user_id = uuid.UUID(user_id_raw)
    except ValueError:
        raise HTTPException(status_code=401, detail="Invalid token payload") from None

    user = await db.scalar(select(User).where(User.id == user_id))
    if user is None:
        raise HTTPException(status_code=401, detail="User no longer exists")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def get_current_workspace(
    request: Request,
    db: DBSession,
    user: CurrentUser,
    x_workspace_id: Annotated[str | None, None] = None,
) -> tuple[Workspace, WorkspaceMember]:
    """Resolve workspace from X-Workspace-Id header, verify membership, activate RLS."""
    x_workspace_id = request.headers.get("x-workspace-id")
    if not x_workspace_id:
        raise HTTPException(status_code=400, detail="Missing X-Workspace-Id header")
    try:
        workspace_id = uuid.UUID(x_workspace_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid workspace id") from None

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

    # Activate RLS for this request's DB session
    await activate_rls(db, str(workspace_id))

    return workspace, membership


CurrentWorkspace = Annotated[tuple[Workspace, WorkspaceMember], Depends(get_current_workspace)]

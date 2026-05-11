"""Phase 11 + 19 — Runbook CRUD + execution + YAML import/export + investigation subgraph.

Routes
------
GET    /api/runbooks                       list workspace runbooks
POST   /api/runbooks                       create runbook
POST   /api/runbooks/from-query            save query as runbook
POST   /api/runbooks/import                import from YAML
GET    /api/runbooks/{id}                  get runbook
PUT    /api/runbooks/{id}                  update runbook
DELETE /api/runbooks/{id}                  delete runbook
GET    /api/runbooks/{id}/export           export as YAML
POST   /api/runbooks/{id}/run              execute with param substitution
POST   /api/runbooks/{id}/run/investigate  run structured investigation subgraph
"""
from __future__ import annotations

import re
import uuid

import yaml
from fastapi import APIRouter, HTTPException, UploadFile, File, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import select

from app.agent.graph import build_agent_graph as build_graph
from app.agent.investigation_subgraph import run_investigation
from app.agent.state import AgentState
from app.api.deps import CurrentUser, CurrentWorkspace, DBSession
from app.models.runbook import Runbook, RunbookExecution
from app.schemas.runbook import (
    RunbookCreate,
    RunbookExecuteOut,
    RunbookExecuteRequest,
    RunbookFromQueryCreate,
    RunbookOut,
    RunbookUpdate,
)

router = APIRouter()

# Re-export from core so existing imports don't break
from app.core.runbook_utils import PARAM_RE as _PARAM_RE, substitute as _substitute  # noqa: E402


async def _get_or_404(rb_id: uuid.UUID, workspace_id: uuid.UUID, db: DBSession) -> Runbook:
    rb = await db.scalar(
        select(Runbook).where(Runbook.id == rb_id, Runbook.workspace_id == workspace_id)
    )
    if rb is None:
        raise HTTPException(status_code=404, detail="Runbook not found")
    return rb


# ─── List ──────────────────────────────────────────────────────────────────

@router.get("", response_model=list[RunbookOut])
async def list_runbooks(
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> list[RunbookOut]:
    workspace, _ = workspace_and_membership
    rows = await db.scalars(
        select(Runbook)
        .where(Runbook.workspace_id == workspace.id)
        .order_by(Runbook.updated_at.desc())
    )
    return [RunbookOut.model_validate(r) for r in rows.all()]


# ─── Create ────────────────────────────────────────────────────────────────

@router.post("", response_model=RunbookOut, status_code=status.HTTP_201_CREATED)
async def create_runbook(
    payload: RunbookCreate,
    workspace_and_membership: CurrentWorkspace,
    user: CurrentUser,
    db: DBSession,
) -> RunbookOut:
    workspace, _ = workspace_and_membership
    rb = Runbook(
        workspace_id=workspace.id,
        created_by=user.id,
        name=payload.name,
        description=payload.description,
        query_template=payload.query_template,
        parameters=[p.model_dump() for p in payload.parameters],
        investigation_steps=payload.investigation_steps,
        tags=payload.tags,
        is_public=payload.is_public,
    )
    db.add(rb)
    await db.commit()
    await db.refresh(rb)
    return RunbookOut.model_validate(rb)


# ─── Save from query ───────────────────────────────────────────────────────

@router.post("/from-query", response_model=RunbookOut, status_code=status.HTTP_201_CREATED)
async def save_from_query(
    payload: RunbookFromQueryCreate,
    workspace_and_membership: CurrentWorkspace,
    user: CurrentUser,
    db: DBSession,
) -> RunbookOut:
    """Convert a one-off query into a reusable runbook template."""
    workspace, _ = workspace_and_membership
    # Auto-detect {{param}} placeholders in the query
    placeholders = _PARAM_RE.findall(payload.query)
    parameters = [{"name": p, "description": "", "default": "", "required": True} for p in set(placeholders)]

    rb = Runbook(
        workspace_id=workspace.id,
        created_by=user.id,
        name=payload.name,
        description=payload.description,
        query_template=payload.query,
        parameters=parameters,
        investigation_steps=[],
        tags=payload.tags,
        is_public=True,
    )
    db.add(rb)
    await db.commit()
    await db.refresh(rb)
    return RunbookOut.model_validate(rb)


# ─── Get / Update / Delete ─────────────────────────────────────────────────

@router.get("/{runbook_id}", response_model=RunbookOut)
async def get_runbook(
    runbook_id: uuid.UUID,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> RunbookOut:
    workspace, _ = workspace_and_membership
    rb = await _get_or_404(runbook_id, workspace.id, db)
    return RunbookOut.model_validate(rb)


@router.put("/{runbook_id}", response_model=RunbookOut)
async def update_runbook(
    runbook_id: uuid.UUID,
    payload: RunbookUpdate,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> RunbookOut:
    workspace, _ = workspace_and_membership
    rb = await _get_or_404(runbook_id, workspace.id, db)
    for field, val in payload.model_dump(exclude_none=True).items():
        if field == "parameters" and val is not None:
            setattr(rb, field, [p if isinstance(p, dict) else p.model_dump() for p in val])
        else:
            setattr(rb, field, val)
    await db.commit()
    await db.refresh(rb)
    return RunbookOut.model_validate(rb)


@router.delete("/{runbook_id}")
async def delete_runbook(
    runbook_id: uuid.UUID,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> dict:
    workspace, _ = workspace_and_membership
    rb = await _get_or_404(runbook_id, workspace.id, db)
    await db.delete(rb)
    await db.commit()
    return {"deleted": True}


# ─── Execute ───────────────────────────────────────────────────────────────

@router.post("/{runbook_id}/run", response_model=RunbookExecuteOut)
async def run_runbook(
    runbook_id: uuid.UUID,
    payload: RunbookExecuteRequest,
    workspace_and_membership: CurrentWorkspace,
    user: CurrentUser,
    db: DBSession,
) -> RunbookExecuteOut:
    """Substitute params into query_template, run agent, record execution."""
    workspace, _ = workspace_and_membership
    rb = await _get_or_404(runbook_id, workspace.id, db)

    # Validate required params
    for p in (rb.parameters or []):
        if p.get("required") and p["name"] not in payload.parameters:
            raise HTTPException(
                status_code=422,
                detail=f"Required parameter '{p['name']}' not provided",
            )

    resolved_query = _substitute(rb.query_template, payload.parameters)

    # Run agent
    workspace_keys: dict = {}
    graph = build_graph(str(workspace.id), workspace_keys)
    initial_state: AgentState = {
        "query": resolved_query,
        "rewritten_queries": [],
        "retrieved_docs": [],
        "answer": "",
        "citations": [],
        "retry_count": 0,
        "conversation_history": [],
        "workspace_id": str(workspace.id),
    }
    result = await graph.ainvoke(initial_state)

    # Record execution
    exec_id = uuid.uuid4()
    execution = RunbookExecution(
        id=exec_id,
        runbook_id=rb.id,
        user_id=user.id,
        parameters=payload.parameters,
    )
    db.add(execution)

    # Update stats
    rb.run_count = (rb.run_count or 0) + 1
    await db.commit()

    return RunbookExecuteOut(
        execution_id=exec_id,
        runbook_id=rb.id,
        resolved_query=resolved_query,
        answer=result.get("answer"),
        citations=result.get("citations", []),
    )


# ─── Investigation subgraph (Phase 19) ────────────────────────────────────────

@router.post("/{runbook_id}/run/investigate")
async def run_investigation_steps(
    runbook_id: uuid.UUID,
    payload: RunbookExecuteRequest,
    workspace_and_membership: CurrentWorkspace,
    user: CurrentUser,
    db: DBSession,
) -> dict:
    """
    Execute each investigation_step as a sequential sub-query via LangGraph subgraph.
    Returns per-step answers + a markdown report.
    """
    workspace, _ = workspace_and_membership
    rb = await _get_or_404(runbook_id, workspace.id, db)

    if not rb.investigation_steps:
        raise HTTPException(
            status_code=400,
            detail="This runbook has no investigation_steps defined.",
        )

    # Validate required params
    for p in (rb.parameters or []):
        if p.get("required") and p["name"] not in payload.parameters:
            raise HTTPException(
                status_code=422,
                detail=f"Required parameter '{p['name']}' not provided",
            )

    report = await run_investigation(
        steps=rb.investigation_steps,
        parameters=payload.parameters,
        workspace_id=str(workspace.id),
    )

    # Record execution
    exec_id = uuid.uuid4()
    db.add(
        RunbookExecution(
            id=exec_id,
            runbook_id=rb.id,
            user_id=user.id,
            parameters=payload.parameters,
        )
    )
    rb.run_count = (rb.run_count or 0) + 1
    await db.commit()

    return {
        "execution_id": str(exec_id),
        "runbook_id": str(rb.id),
        **report.to_dict(),
    }


# ─── YAML export (Phase 19) ───────────────────────────────────────────────────

@router.get("/{runbook_id}/export", response_class=PlainTextResponse)
async def export_runbook_yaml(
    runbook_id: uuid.UUID,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> PlainTextResponse:
    """Export a runbook as YAML — suitable for version control."""
    workspace, _ = workspace_and_membership
    rb = await _get_or_404(runbook_id, workspace.id, db)

    doc = {
        "name": rb.name,
        "description": rb.description or "",
        "query_template": rb.query_template,
        "parameters": rb.parameters or [],
        "investigation_steps": rb.investigation_steps or [],
        "tags": rb.tags or [],
        "is_public": rb.is_public,
    }
    return PlainTextResponse(
        content=yaml.dump(doc, default_flow_style=False, allow_unicode=True, sort_keys=False),
        media_type="text/yaml",
        headers={"Content-Disposition": f'attachment; filename="{rb.name}.yaml"'},
    )


# ─── YAML import (Phase 19) ───────────────────────────────────────────────────

@router.post("/import", response_model=RunbookOut, status_code=status.HTTP_201_CREATED)
async def import_runbook_yaml(
    workspace_and_membership: CurrentWorkspace,
    user: CurrentUser,
    db: DBSession,
    file: UploadFile = File(...),
) -> RunbookOut:
    """Import a runbook from an uploaded YAML file."""
    workspace, _ = workspace_and_membership

    if file.content_type not in ("text/yaml", "application/x-yaml", "application/octet-stream", "text/plain"):
        raise HTTPException(status_code=400, detail="File must be YAML")

    raw = await file.read()
    try:
        doc = yaml.safe_load(raw.decode("utf-8"))
    except yaml.YAMLError as exc:
        raise HTTPException(status_code=422, detail=f"Invalid YAML: {exc}") from exc

    if not isinstance(doc, dict):
        raise HTTPException(status_code=422, detail="YAML must be a mapping")

    name = doc.get("name")
    query_template = doc.get("query_template")
    if not name or not query_template:
        raise HTTPException(
            status_code=422,
            detail="YAML must contain 'name' and 'query_template'",
        )

    rb = Runbook(
        workspace_id=workspace.id,
        created_by=user.id,
        name=str(name),
        description=doc.get("description") or None,
        query_template=str(query_template),
        parameters=doc.get("parameters") or [],
        investigation_steps=doc.get("investigation_steps") or [],
        tags=doc.get("tags") or [],
        is_public=bool(doc.get("is_public", True)),
    )
    db.add(rb)
    await db.commit()
    await db.refresh(rb)
    return RunbookOut.model_validate(rb)

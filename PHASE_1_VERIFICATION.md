# Phase 1 Verification Steps

This phase ships the foundation: Postgres + ElasticSearch + Redis, backend (FastAPI + Alembic + auth + workspaces), and frontend (Next.js dashboard shell with login/signup/onboarding). The agent, search, and ingestion are all stubbed for later phases.

## 0. One-time setup

```bash
cd C:/Users/Admin/Downloads/projects/rootscope
cp .env.example .env

# Generate a Fernet key:
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
# Paste the result into .env as FERNET_KEY=...

# Generate a JWT secret:
python -c "import secrets; print(secrets.token_urlsafe(48))"
# Replace the placeholder JWT_SECRET in .env
```

## 1. Bring up the stack

```bash
docker compose up --build
```

The `backend` container runs `alembic upgrade head` before launching uvicorn, so the schema (migrations 001–006) lands automatically on first boot.

## 2. Backend smoke tests

In a separate shell:

```bash
# Health
curl http://localhost:8000/health
# {"status":"ok"}

# Swagger UI
open http://localhost:8000/docs

# Signup
curl -X POST http://localhost:8000/api/auth/signup \
  -H 'Content-Type: application/json' \
  -d '{"email":"alice@example.com","password":"hunter2hunter2","name":"Alice"}'
# Returns access_token + user

TOKEN=...  # paste the access_token

# Create workspace
curl -X POST http://localhost:8000/api/workspaces \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"name":"Acme Robotics","slug":"acme"}'

# List my workspaces
curl http://localhost:8000/api/workspaces \
  -H "Authorization: Bearer $TOKEN"

# Login (different token, same user)
curl -X POST http://localhost:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"alice@example.com","password":"hunter2hunter2"}'
```

## 3. Frontend smoke tests

Visit http://localhost:3000:

1. Landing page → click **Get started**
2. Signup form → submit valid email + 8+ char password → lands on `/onboarding`
3. Workspace form → submit `Acme Robotics` (slug auto-fills) → lands on `/chat`
4. Sidebar shows: Chat, Runbooks, Analytics, Data sources, Settings, Traces
5. Click **Settings** → workspace metadata + your membership row should render
6. Click the **Sign out** button → returns to `/login`
7. Sign back in → lands on `/chat` with workspace already selected

## 4. Multi-tenancy sanity check

```bash
# Sign up a second user
curl -X POST http://localhost:8000/api/auth/signup \
  -H 'Content-Type: application/json' \
  -d '{"email":"bob@example.com","password":"hunter2hunter2"}'

# Bob creates his own workspace
TOKEN_BOB=...
curl -X POST http://localhost:8000/api/workspaces \
  -H "Authorization: Bearer $TOKEN_BOB" \
  -H 'Content-Type: application/json' \
  -d '{"name":"Bob LLC","slug":"bob-llc"}'

# Bob tries to read Alice's workspace via header → expect 403
curl http://localhost:8000/api/workspaces/current/info \
  -H "Authorization: Bearer $TOKEN_BOB" \
  -H "X-Workspace-Id: <alice-workspace-uuid>"
# {"detail":"Not a member of this workspace"}
```

## 5. Known limitations (deferred to later phases)

- No data source forms (Phase 2)
- No ingestion (Phase 3) → `/chat` shows a placeholder
- No agent / search / streaming (Phases 4–7)
- No invite-by-email (Phase 18) — `POST /api/workspaces/{id}/members` only binds an existing user
- No automated tests yet — `tests/` is an empty package

## 6. If something fails

| Symptom | Likely cause | Fix |
|---|---|---|
| `RuntimeError: FERNET_KEY is not set` | `.env` missing or not read | regenerate key, restart `backend` container |
| `passlib` AttributeError on first signup | bcrypt 4.x incompat with passlib 1.7.4 | already pinned via `passlib[bcrypt]>=1.7.4`; if it surfaces, add `bcrypt<4.1` to pyproject.toml |
| Frontend can't reach backend | CORS / wrong API URL | confirm `NEXT_PUBLIC_API_URL=http://localhost:8000` in `.env` |
| Migrations fail with `vector` not found | running on plain Postgres, not pgvector image | docker-compose pulls `pgvector/pgvector:pg16` — `docker compose down -v` to recreate |

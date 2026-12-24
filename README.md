# Reverse AI Studio

An evidence-based, defensive static **Android APK analysis platform** designed for authorized inspection of Android applications.

> **Security invariant:** Uploaded APK files are **never executed** on the host or API server. Static analysis tools are designed to run inside isolated, non-root worker containers with restricted filesystem access, CPU/memory limits, and disabled external network egress.

---

## Current Status

- **Phase 1 — Foundation (Implemented):** FastAPI backend, SQLAlchemy ORM, Alembic initial migration (`0001_initial_schema.py`), JWT authentication, user-scoped project CRUD, structured JSON logging, centralized error handling, React + Vite + TypeScript + Tailwind dashboard, collapsible sidebar, dark/light theme toggle, Docker Compose configuration.
- **Phase 2 — APK Upload & Real Metadata Extraction (Implemented):** Drag-and-drop upload with live progress, strict archive validation (extension, ZIP magic bytes, size limit, entry limit, compression ratio zip-bomb check, path traversal & symlink rejection), SHA-256 hashing, per-user duplicate detection, secure UUID-keyed local storage (with optional MinIO adapter interface), real metadata & icon extraction (`androguard` primary engine + pure-Python ZIP/AXML fallback), honest extraction limitations reporting, declared permissions view, external AI consent toggle, and complete project deletion.
- **Phases 3–6 (Roadmap / Placeholder views only — no fabricated data):** Celery sequential pipeline with JADX/APKTool/framework detection, VS Code-inspired Monaco source explorer, API reference explorer, React Flow architecture diagrams, provider-independent AI RAG assistant (Gemini/OpenAI/Ollama), defensive security & static performance analysis, and PDF/JSON reports.

See [ARCHITECTURE.md](./ARCHITECTURE.md) for the complete folder layout, database schema, API contracts, and checklist.

---

## Quick Start (Local Development)

### 1. Backend (FastAPI + SQLite by default)

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env

# Run database migrations
alembic upgrade head

# Start API server
uvicorn app.main:app --reload --port 8000
```

API documentation will be available at `http://localhost:8000/docs`.

### 2. Frontend (React + Vite + TypeScript)

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api` requests to `http://localhost:8000` automatically.

---

## Docker Compose (PostgreSQL + Redis + Isolated Worker)

```bash
cp .env.example .env
# Edit .env and set strong POSTGRES_PASSWORD and SECRET_KEY values
docker compose up --build
```

Services:
- Frontend: `http://localhost:5173`
- Backend API: `http://localhost:8000`
- PostgreSQL & Redis: internal network only (`internal: true`)
- Celery Worker: single sequential non-root worker (`--concurrency=1`), CPU/memory capped, `cap_drop: ALL`, `no-new-privileges: true`

---

## Running Tests & Verification

### Backend tests

```powershell
cd backend
pytest -v
```

### Frontend typecheck & production build

```powershell
cd frontend
npm run typecheck
npm run build
```

---

## Environment Variables

See `.env.example` and `backend/.env.example` for all supported configuration variables. Never commit real API keys or production secrets.

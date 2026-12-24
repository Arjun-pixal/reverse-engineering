# Reverse AI Studio — Architecture & Implementation Plan

## 1. Platform Objective

**Reverse AI Studio** is a production-oriented, defensive static Android APK analysis platform. Users upload Android APK files they own or are authorized to inspect, examine their internal structure, explore recoverable resources/source code, and ask evidence-based questions via an AI assistant.

Core engineering invariants:
- **Evidence-based only**: Never fabricate source code, API endpoints, architecture, or runtime behavior. Missing data is explicitly reported as unavailable with clear limitations.
- **No APK execution**: Uploaded APK files are never executed on the host or API server.
- **Isolated static analysis**: Heavy tools (JADX, APKTool, Androguard) run inside non-root worker containers with restricted filesystem access, CPU/memory limits, timeouts, and disabled network access.
- **Secret redaction & privacy**: Sensitive values are masked in reports and external AI requests. Explicit user consent is required before sending analyzed content to external AI providers.

---

## 2. Folder Structure

```text
reverse-ai-studio/
├── backend/
│   ├── alembic/
│   │   ├── versions/
│   │   │   └── 0001_initial_schema.py
│   │   ├── env.py
│   │   └── script.py.mako
│   ├── alembic.ini
│   ├── app/
│   │   ├── api/
│   │   │   ├── deps.py               # Auth, DB session, ownership guards
│   │   │   └── v1/
│   │   │       ├── router.py         # Aggregated v1 router
│   │   │       ├── auth.py           # Register, login, refresh, /me
│   │   │       ├── health.py         # Liveness & readiness probes
│   │   │       ├── projects.py       # CRUD, upload APK, metadata, history, icon
│   │   │       └── jobs.py           # Job status, SSE progress stream, cancel (Phase 3+)
│   │   ├── core/
│   │   │   ├── config.py             # Pydantic Settings from env vars
│   │   │   ├── exceptions.py         # Centralized domain exceptions & handlers
│   │   │   ├── logging.py            # Structured JSON logging
│   │   │   └── security.py           # Password hashing (bcrypt/pbkdf2), JWT tokens
│   │   ├── db/
│   │   │   ├── base.py               # SQLAlchemy declarative base
│   │   │   └── session.py            # Engine, SessionLocal, get_db dependency
│   │   ├── models/
│   │   │   ├── user.py
│   │   │   ├── project.py
│   │   │   ├── apk_artifact.py
│   │   │   ├── apk_metadata.py
│   │   │   └── analysis_job.py
│   │   ├── schemas/
│   │   │   ├── auth.py
│   │   │   ├── common.py
│   │   │   ├── project.py
│   │   │   ├── apk.py
│   │   │   └── job.py
│   │   ├── services/
│   │   │   ├── apk_validator.py      # ZIP safety, path traversal, zip-bomb, magic bytes, SHA-256
│   │   │   ├── metadata_extractor.py # Real APK metadata & icon extraction (Androguard + ZIP/AXML fallback)
│   │   │   ├── storage.py            # Local file storage adapter + optional MinIO adapter interface
│   │   │   └── project_service.py    # Transactional upload, dedup, deletion, ownership checks
│   │   ├── workers/
│   │   │   ├── celery_app.py         # Celery + Redis configuration (Phase 3 ready)
│   │   │   └── tasks.py              # Sequential analysis task stubs (Phase 3 ready)
│   │   └── main.py                   # FastAPI application entrypoint
│   ├── tests/
│   │   ├── conftest.py
│   │   ├── test_auth.py
│   │   ├── test_apk_validator.py
│   │   └── test_projects_and_upload.py
│   ├── Dockerfile
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── api/
│   │   │   ├── client.ts             # Axios instance with JWT interceptor & error normalization
│   │   │   ├── auth.ts
│   │   │   └── projects.ts
│   │   ├── components/
│   │   │   ├── layout/
│   │   │   │   ├── AppShell.tsx      # Collapsible sidebar + top bar + theme toggle
│   │   │   │   └── ProtectedRoute.tsx
│   │   │   ├── ui/                   # Reusable shadcn/ui-inspired primitives
│   │   │   │   ├── badge.tsx
│   │   │   │   ├── button.tsx
│   │   │   │   ├── card.tsx
│   │   │   │   ├── input.tsx
│   │   │   │   ├── skeleton.tsx
│   │   │   │   └── alert.tsx
│   │   │   └── upload/
│   │   │       └── ApkDropzone.tsx   # Drag-and-drop APK uploader with progress bar
│   │   ├── pages/
│   │   │   ├── LoginPage.tsx
│   │   │   ├── RegisterPage.tsx
│   │   │   ├── ProjectsPage.tsx      # Project listing, creation, upload modal, deletion
│   │   │   ├── ProjectOverviewPage.tsx # Real APK metadata, icon, signing, permissions & history
│   │   │   └── ModulePlaceholderPage.tsx # Honest Phase 3-6 roadmap states (no fake data)
│   │   ├── store/
│   │   │   ├── authStore.ts          # Zustand auth state (token + user)
│   │   │   └── themeStore.ts         # Zustand dark/light theme state
│   │   ├── types/
│   │   │   └── api.ts                # Strong TypeScript contracts matching FastAPI schemas
│   │   ├── lib/
│   │   │   └── utils.ts              # cn(), formatBytes(), formatDate()
│   │   ├── App.tsx
│   │   ├── main.tsx
│   │   └── index.css                 # Tailwind CSS + dark/light CSS variables
│   ├── index.html
│   ├── package.json
│   ├── postcss.config.js
│   ├── tailwind.config.js
│   ├── tsconfig.json
│   ├── vite.config.ts
│   └── Dockerfile
├── docker-compose.yml
├── .env.example
├── .gitignore
└── README.md
```

---

## 3. Database Schema

1. **`users`**
   - `id` (UUID PK)
   - `email` (VARCHAR(255), UNIQUE, NOT NULL, indexed)
   - `full_name` (VARCHAR(120), NOT NULL)
   - `hashed_password` (VARCHAR(255), NOT NULL)
   - `is_active` (BOOLEAN, default TRUE)
   - `created_at`, `updated_at` (TIMESTAMPTZ)

2. **`projects`**
   - `id` (UUID PK)
   - `owner_id` (UUID FK -> `users.id` ON DELETE CASCADE, indexed)
   - `name` (VARCHAR(160), NOT NULL)
   - `description` (TEXT, nullable)
   - `status` (VARCHAR(32): `created`, `uploaded`, `analyzing`, `completed`, `failed`)
   - `external_ai_consent` (BOOLEAN, default FALSE)
   - `created_at`, `updated_at` (TIMESTAMPTZ)

3. **`apk_artifacts`**
   - `id` (UUID PK)
   - `project_id` (UUID FK -> `projects.id` ON DELETE CASCADE, indexed)
   - `owner_id` (UUID FK -> `users.id` ON DELETE CASCADE, indexed)
   - `original_filename` (VARCHAR(255), NOT NULL)
   - `storage_key` (VARCHAR(512), UNIQUE, NOT NULL)
   - `sha256` (CHAR(64), NOT NULL, indexed)
   - `file_size_bytes` (BIGINT, NOT NULL)
   - `entry_count` (INTEGER, NOT NULL)
   - `uncompressed_size_bytes` (BIGINT, NOT NULL)
   - `compression_ratio` (FLOAT, NOT NULL)
   - `is_duplicate` (BOOLEAN, default FALSE)
   - `duplicate_of_artifact_id` (UUID FK -> `apk_artifacts.id` ON DELETE SET NULL, nullable)
   - `uploaded_at` (TIMESTAMPTZ)

4. **`apk_metadata`**
   - `id` (UUID PK)
   - `artifact_id` (UUID FK -> `apk_artifacts.id` ON DELETE CASCADE, UNIQUE)
   - `app_name` (VARCHAR(255), nullable)
   - `package_name` (VARCHAR(255), nullable, indexed)
   - `version_name` (VARCHAR(128), nullable)
   - `version_code` (VARCHAR(64), nullable)
   - `min_sdk` (VARCHAR(32), nullable)
   - `target_sdk` (VARCHAR(32), nullable)
   - `compile_sdk` (VARCHAR(32), nullable)
   - `icon_storage_key` (VARCHAR(512), nullable)
   - `icon_content_type` (VARCHAR(64), nullable)
   - `has_manifest` (BOOLEAN, default FALSE)
   - `has_dex` (BOOLEAN, default FALSE)
   - `dex_count` (INTEGER, default 0)
   - `native_abis` (JSON, default `[]`)
   - `declared_permissions` (JSON, default `[]`)
   - `signing_info` (JSON, default `{}`)
   - `extraction_engine` (VARCHAR(64), NOT NULL) — e.g., `androguard`, `zip+axml_fallback`, `zip_inspector`
   - `extraction_limitations` (JSON, default `[]`)
   - `extracted_at` (TIMESTAMPTZ)

5. **`analysis_jobs`** (Phase 3 ready)
   - `id` (UUID PK)
   - `project_id` (UUID FK -> `projects.id` ON DELETE CASCADE, indexed)
   - `artifact_id` (UUID FK -> `apk_artifacts.id` ON DELETE CASCADE)
   - `celery_task_id` (VARCHAR(255), nullable, indexed)
   - `status` (VARCHAR(32): `queued`, `running`, `completed`, `failed`, `cancelled`)
   - `current_stage` (VARCHAR(64), nullable)
   - `progress_percent` (INTEGER, default 0)
   - `stage_results` (JSON, default `{}`)
   - `error_message` (TEXT, nullable)
   - `created_at`, `started_at`, `completed_at` (TIMESTAMPTZ)

---

## 4. API Contracts (v1)

### Authentication (`/api/v1/auth`)
- `POST /register` -> `201 Created` (`UserResponse` + `TokenResponse`)
- `POST /login` -> `200 OK` (`TokenResponse` + `UserResponse`)
- `GET /me` -> `200 OK` (`UserResponse`)

### Projects & APK Upload (`/api/v1/projects`)
- `GET /` -> `200 OK` (list of user-owned projects with latest artifact summary)
- `POST /` -> `201 Created` (create project)
- `GET /{project_id}` -> `200 OK` (project detail + artifacts + latest metadata)
- `DELETE /{project_id}` -> `204 No Content` (cascades DB records & deletes stored APK/icon files)
- `POST /{project_id}/upload` -> `201 Created` (multipart `file` upload, validates archive safety, computes SHA-256, checks duplicates within user scope, stores file safely, extracts real APK metadata & icon)
- `GET /{project_id}/history` -> `200 OK` (artifact upload & analysis job history)
- `GET /{project_id}/artifacts/{artifact_id}/icon` -> `200 OK` (streams extracted icon image, owner-scoped)
- `GET /{project_id}/metadata` -> `200 OK` (latest extracted metadata)

### Health (`/api/v1/health`)
- `GET /` -> `200 OK` (`{ "status": "ok", "version": "0.1.0", "database": "ok" }`)

### Background Jobs (`/api/v1/jobs` — scaffolded for Phase 3)
- `POST /projects/{project_id}/analyze` -> `202 Accepted` (enqueues sequential analysis job in Celery)
- `GET /{job_id}` -> `200 OK`
- `GET /{job_id}/events` -> `200 OK` (`text/event-stream` SSE)
- `POST /{job_id}/cancel` -> `200 OK`

---

## 5. Implementation Checklist

### Phase 1: Frontend & Backend Foundation
- [x] Architecture, folder structure, database schema, API contracts
- [ ] FastAPI backend with Pydantic settings, structured logging, centralized exception handlers
- [ ] SQLAlchemy models + Alembic initial migration (`0001_initial_schema.py`)
- [ ] JWT authentication (register, login, `/me`, protected dependencies)
- [ ] Project CRUD with strict user-scoped ownership enforcement & complete file deletion
- [ ] React + Vite + TypeScript + Tailwind CSS + Zustand + TanStack Query + Axios
- [ ] Dark/light theme toggle & collapsible VS Code/developer dashboard sidebar
- [ ] Auth pages (Login, Register) & Protected routes
- [ ] Docker Compose (PostgreSQL, Redis, backend, worker, frontend)

### Phase 2: APK Upload & Real Metadata Extraction
- [ ] Safe APK archive validator (extension, ZIP magic bytes, size limit, entry limit, compression ratio zip-bomb check, path traversal rejection, SHA-256 hashing)
- [ ] Per-user duplicate APK detection
- [ ] Secure local storage adapter (UUID keys, never trusting user filenames) + optional MinIO adapter interface
- [ ] Real metadata extraction service:
  - Primary: `androguard` (when installed) for full manifest, app name, package, version, SDKs, permissions, signing certs, icon
  - Graceful fallback: standard-library ZIP + binary `AndroidManifest.xml` / signing block inspector so upload & metadata extraction work reliably even without heavy optional native deps
- [ ] Drag-and-drop APK upload UI with real Axios upload progress
- [ ] Project Overview dashboard showing real metadata, icon, SHA-256, duplicate badge, permissions, native ABIs, signing info, and honest extraction limitations
- [ ] Automated backend tests (auth, validator security checks, end-to-end upload/metadata/dedup/delete) + frontend typecheck & build verification

### Phase 3–6 (Roadmap — Planned, Not Fabricated)
- [ ] Phase 3: Celery sequential worker pipeline, JADX/APKTool integration, multi-signal framework detection, live SSE progress
- [ ] Phase 4: VS Code-inspired Source Explorer (Monaco Editor), API Reference Explorer, Resources viewer
- [ ] Phase 5: Provider-independent AI assistant (Gemini/OpenAI/Ollama) with RAG & consent gate, React Flow Architecture diagrams
- [ ] Phase 6: Defensive security analysis with secret redaction, static performance observations, PDF/JSON reports, hardened deployment

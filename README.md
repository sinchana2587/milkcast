# MILKCAST — Multi-Centre Milk Arrival Forecasting & Capacity Intelligence Platform

MILKCAST is a multi-tenant B2B SaaS decision-support platform for dairy cooperatives and milk unions. It converts historical shift-level milk collection records into arrival forecasts, evaluates storage/chilling capacity headroom, identifies risks, and surfaces explainable alerts and operational reports before milk arrives.

> **Product Scope Notice:** MILKCAST is strictly a decision-support platform. It does **not** automatically redirect milk, dispatch tankers, or control chilling hardware, and it uses **no generative AI or external LLM APIs**. All forecasting, anomaly detection, and capacity risk classifications are implemented via transparent statistical calculations and deterministic business rules.

---

## Technology Stack

- **Frontend:** React 19, JavaScript (JSX), Vite, React Router v7, Tailwind CSS v4, Recharts, Axios, React Hook Form, Lucide Icons, Vitest + React Testing Library.
- **Backend:** Python 3.14, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, PyJWT, Argon2id (`argon2-cffi`), NumPy, scikit-learn (optional chronological evaluation-only Random Forest). See `backend/requirements.txt`.
- **Database:** PostgreSQL 16+ (normalized relational schema, foreign keys, check constraints, unique constraints, indexes, transactions).
- **Testing:** Pytest + FastAPI `TestClient` against PostgreSQL (`milkcast_test`), plus Vitest for frontend unit/component tests.

---

## Project Structure

```text
MILKCAST/
  backend/
    app/
      alerts/          # Deterministic anomaly & capacity alert generation
      capacity/        # Snapshot validation, available capacity & risk classification
      core/            # Config (12-factor env) & unified JSON error handling
      database/        # SQLAlchemy engine, Base & session dependency
      forecasting/     # Comparable-day, rolling, weekday-adjusted & chronological backtest
      models/          # PostgreSQL ORM tables & constraints
      routes/          # Thin REST API routers (/api/v1/*) delegating to services (incl. societies, environment, planning)
      schemas/         # Strict Pydantic input/output models (extra="forbid")
      security/        # Argon2id, JWT, RBAC/tenant deps (ADMIN, PROCUREMENT_MANAGER, OPERATOR), rate limiter
      services/        # Shared serializers, queries, dashboard, reports, weather, seasonal, planning & audit
      utils/           # Timezone, pagination, sorting & formula-safe CSV export
    migrations/        # Alembic database migrations
    tests/             # Pytest integration & security test suite
    alembic.ini
    pytest.ini
    requirements.txt   # Pinned direct Python dependencies
  frontend/
    src/
      assets/          # Custom MILKCAST brand logo
      components/ui/   # Accessible UI primitives (Table, KpiCard, Modal, Drawer, etc.)
      context/         # In-memory AuthContext & SettingsContext
      hooks/           # Reusable hooks
      layouts/         # Responsive AppLayout (role-based sidebar) & AuthLayout
      pages/           # Admin (/admin/*), Procurement Manager (/manager/*), Operator (/centre/*) & Auth pages
      routes/          # ProtectedRoute & RoleRoute guards
      services/        # Axios client (single-flight refresh + CSRF) & domain API modules
      utils/           # Formatters & error extractors
    vite.config.js
  docs/
    ARCHITECTURE.md  # Internal architecture, auth flow & forecasting/capacity formulas
    API.md             # Complete REST API v1 contract
    DEPLOYMENT.md      # Production deployment, HTTPS, backup & restore guide
  scripts/
    bootstrap_admin.py # Secure CLI bootstrap for first organization & admin
    seed_demo.py       # Development-only synthetic demo dataset seeder (--reset)
    dev-db.ps1         # Isolated local Windows PostgreSQL cluster helper (port 5433)
  .env.example
  DEVELOPMENT_STATUS.md
  README.md
```

---

## Local Development Setup

### 1. Prerequisites
- Python 3.12+ (tested on Python 3.14)
- Node.js 20+ and npm
- PostgreSQL 16+

### 2. Environment Variables
Copy `.env.example` to `backend/.env` and configure values:

| Variable | Description | Example / Default |
|---|---|---|
| `ENVIRONMENT` | `development`, `test`, or `production` | `development` |
| `DATABASE_URL` | SQLAlchemy PostgreSQL URL | `postgresql+psycopg://milkcast:PASS@localhost:5433/milkcast` |
| `TEST_DATABASE_URL` | Isolated PostgreSQL DB for Pytest | `postgresql+psycopg://milkcast:PASS@localhost:5433/milkcast_test` |
| `JWT_SECRET_KEY` | Random secret (>=32 chars required in production) | *(generate via `secrets.token_urlsafe(48)`)* |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | Short-lived access JWT lifetime | `15` |
| `JWT_REFRESH_TOKEN_EXPIRE_DAYS` | Refresh session lifetime (`remember=true`) | `7` |
| `PASSWORD_RESET_TOKEN_EXPIRE_MINUTES` | Single-use reset token expiry | `30` |
| `FRONTEND_URL` | Base URL for reset links | `http://localhost:5173` |
| `BACKEND_URL` | Public backend base URL | `http://localhost:8000` |
| `CORS_ORIGINS` | Comma-separated allowed origins (no `*` in prod) | `http://localhost:5173` |
| `SMTP_HOST` / `SMTP_PORT` / ... | Optional SMTP server; if empty in dev, emails write to `backend/.outbox/` | *(empty)* |

### 3. PostgreSQL Setup & Migrations

If using the isolated Windows dev PostgreSQL helper (uses local binaries on port `5433` so system clusters are untouched):

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\dev-db.ps1 init
powershell -ExecutionPolicy Bypass -File .\scripts\dev-db.ps1 start
```

Or create databases `milkcast` and `milkcast_test` in your own PostgreSQL instance and update `backend/.env`.

Run Alembic migrations from `backend/`:

```powershell
cd backend
.\.venv\Scripts\alembic.exe upgrade head
```

### 4. Bootstrap First Administrator (Production / Real Orgs)

There is no public administrator registration endpoint. Create an organization and its initial Union Administrator securely via CLI:

```powershell
cd backend
.\.venv\Scripts\python.exe ..\scripts\bootstrap_admin.py `
  --org-name "Kaveri Milk Union" `
  --org-code "KAVERI" `
  --admin-name "Union Admin" `
  --admin-email "admin@kaveridairy.org"
```

### 5. Seed Synthetic Demonstration Data (Development Only)

Populates a clearly marked `DEMO_SAHYADRI` organization (`is_demo=True`) with 2 processing plants, 3 village societies, 3 centres, Admin/Manager/Operator logins, 45 days of synthetic morning/evening collections (with an early monsoon onset ramp), weather & environmental logs, fleet tankers, inventory & supply commitments, capacity snapshots, forecasts, and alerts. Refuses to run in `ENVIRONMENT=production`.

```powershell
cd backend
.\.venv\Scripts\python.exe ..\scripts\seed_demo.py --reset
```

Default development demo credentials (override via `DEMO_ADMIN_PASSWORD` / `DEMO_OPERATOR_PASSWORD`):
- **Union Admin:** `admin@demo.milkcast.org` / `MilkcastAdmin!2026`
- **Procurement Manager:** `manager@demo.milkcast.org` / `MilkcastMgr!2026`
- **Operators:** `operator.north@demo.milkcast.org`, `operator.east@demo.milkcast.org`, `operator.south@demo.milkcast.org` / `MilkcastOper!2026`

### 6. Run Backend & Frontend

**Backend (FastAPI + Swagger UI):**
```powershell
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload
```
- API Docs (Swagger): `http://127.0.0.1:8000/docs`
- Health Check: `http://127.0.0.1:8000/health`

**Frontend (React + Vite):**
```powershell
cd frontend
npm run dev
```
- Web App: `http://127.0.0.1:5173` (proxies `/api/*` to `http://127.0.0.1:8000`).

---

## Testing Commands

**Backend (Pytest against PostgreSQL `milkcast_test`):**
```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
```

**Frontend (Vitest + Production Build):**
```powershell
cd frontend
npm test
npm run build
```

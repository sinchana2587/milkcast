# MILKCAST Development Status

Last updated: 2026-12-10

## Completed Features

### Database & Migrations (PostgreSQL + Alembic)
- Normalized 21-table PostgreSQL schema: core tables (`organizations`, `organization_settings`, `processing_plants`, `village_societies`, `users`, `collection_centres`), operations (`milk_collections` incl. optional `contributing_farmer_count`, `fat_pct`, `snf_pct`; `collection_corrections`, `capacity_snapshots`, `forecast_runs`, `forecasts` incl. `explanation`, `forecast_evaluations`, `alerts`, `audit_logs`), auth (`auth_sessions`, `refresh_tokens`, `password_reset_tokens`), and Agritech planning/environment (`weather_observations`, `environmental_observations`, `tanker_records`, `tanker_assignments`, `inventory_records`, `supply_commitments`).
- Enforced foreign keys, unique constraints (`organizations.code`, `users.email`, `(organization_id, centre_code)`, `(organization_id, society_code)`, `(centre_id, collection_date, shift)`), partial unique active-alert index (`uq_alerts_active_dedup`), non-negative checks, and query indexes.
- Alembic migrations (`cd32dee8930d_initial_schema.py` -> `4cb43af58676_agritech_seasonal_operations.py`) applied cleanly to head.

### Authentication, Sessions & Security
- Argon2id password hashing (`argon2-cffi`) with timing-equalized verification and 10+ char letter+digit policy.
- Short-lived JWT access tokens (`PyJWT`) + HttpOnly refresh cookie (`mc_refresh`) with token rotation and reuse/replay detection that revokes the compromised session.
- Double-submit CSRF verification (`mc_csrf` cookie + `X-CSRF-Token` header) on refresh & logout.
- Single-use expiring SHA-256 hashed password reset tokens (SMTP or dev `.outbox/`).
- Account lockout after repeated failed logins, per-IP/email sliding-window rate limiting, forced password change for new operators (`must_change_password`), and session invalidation on deactivation/password change.
- Strict backend multi-tenant (`organization_id`) and role/centre (`ADMIN` vs `PROCUREMENT_MANAGER` vs `OPERATOR`) isolation across every route; `extra="forbid"` on Pydantic inputs.
- Audit logging for security and operational mutations without exposing secrets.

### Core Domain Modules & APIs (`/api/v1`)
- **Union Hierarchy & Societies:** Union -> Village Societies (`village_societies`) -> Collection Centres (`collection_centres`) -> Processing Plants (`processing_plants`).
- **Centres & Users:** Full CRUD, activation/deactivation, `OPERATOR` and `PROCUREMENT_MANAGER` account creation, centre assignment, admin-issued single-use reset link.
- **Milk Collections:** Shift-level (`MORNING`/`EVENING`) collection entry with duplicate prevention (`409 DUPLICATE_COLLECTION`), genuine zero support, optional quality (`fat_pct`, `snf_pct`) & contributing farmer count, CSV bulk import (`POST /collections/import`), backdate/future-date validation, authorized admin correction workflow with immutable `CollectionCorrection` history, summary statistics, and formula-safe CSV export.
- **Statistical & Seasonal Forecasting:** `SEASONAL_MULTI_FACTOR` (incorporating recent momentum, rainfall spike / monsoon onset, THI heat stress, fodder, herd health, and contributing farmer trends), `COMPARABLE_DAY_AVG`, `ROLLING_AVG`, `WEEKDAY_ADJUSTED_ROLLING`, up to 30-day horizons, Union/Society/Centre hierarchy rollups (`GET /forecasts/hierarchy`), non-destructive Early Monsoon surge simulator (`POST /forecasts/simulate-monsoon`), plain-language `explanation` & contributing driver factors, missing vs genuine-zero distinction, and chronological walk-forward backtest (`MAE`, `WAPE`, `bias_pct`, incl. optional `RANDOM_FOREST`).
- **Seasonal & Environmental Intelligence:** Observed vs forecast weather (Open-Meteo daily sync with graceful `API_UNAVAILABLE` offline fallback), THI heat stress, monsoon turning-point detection, fodder/herd-health/lactation tracking (`environmental_observations`), explicit missing-data disclosure, and strictly labelled competition reference context (`VENUE_REFERENCE_CONTEXT`).
- **Capacity, Surplus/Shortfall, Tankers & Processing:** `Available = Installed - Occupied - Unavailable`, surplus/shortfall gap analysis vs commitments/chilling, additional tanker load estimates (marked clearly as capacity estimate only, never confirmed dispatch), fleet & assignment tracking, processing plant capacity & configurable powder/butter conversion assumptions (`excess_powder_stock_tonnes` high-stock caution).
- **Alerts & Anomaly Detection:** Deterministic generation for capacity warnings, over-capacity risk, missing capacity data, missing collections, unusual increase/decrease, sustained trend, high forecast uncertainty, plus `POTENTIAL_SURPLUS`, `POTENTIAL_SHORTFALL`, `MONSOON_TRANSITION`, `FODDER_SHORTAGE`, `HERD_HEALTH_CONCERN`, and `WEATHER_DATA_UNAVAILABLE`, with active alert deduplication and `OPEN -> ACKNOWLEDGED -> RESOLVED` workflow.
- **Dashboard, Reports & Settings:** Role-scoped overview KPIs, Recharts analytics endpoints incl. Village Society Contribution, 13 backend report types with CSV export, audit log viewer, and configurable planning/monsoon thresholds.

### Frontend (`frontend/`)
- React 19 + Vite + Tailwind CSS v4 enterprise SaaS UI with `#14283D` navy sidebar, `#159B91` teal primary actions, responsive layout, in-memory token management, single-flight refresh interceptor, strict Admin (`/admin/*`), Procurement Manager (`/manager/*`), and Operator (`/centre/*`) navigation separation, Early Monsoon 7-step interactive demo walkthrough (`/demo-scenario`), and `DEMONSTRATION DATA` indicator for demo organizations.

### Code Quality & Architecture Refactoring
- **Backend Service Extraction:** Extracted shared ORM-to-schema serializers (`services/serializers.py`), shared query/session-revocation helpers (`services/queries.py`), dashboard analytics (`services/dashboard.py`), and dispatch-table report builders (`services/reports.py`) out of route modules; removed dead ternary code (`routes/dashboard.py`), inline imports (`routes/centres.py`), and cross-router private helper coupling.
- **Forecasting Engine Clarity (`forecasting/engine.py`):** Decomposed per-method forecasting functions, shared Random Forest feature extraction, and documented statistical formulas cleanly while keeping calculations identical.
- **Frontend Modularization (`frontend/src/`):** Extracted reusable `useCentresList` hook and `FormAlert` component; decomposed large multi-modal pages (`forecasts/`, `users/`, `collections/`, `capacity/`, `centres/`, `alerts/`, `dashboard/`); fixed observation volume/status field mapping (`quantity_l` / `outlier`) in `ForecastDetailDrawer.jsx`.

### Scripts & Documentation
- `scripts/bootstrap_admin.py`: Secure CLI initial admin & organization setup (no hardcoded credentials).
- `scripts/seed_demo.py`: Development-only synthetic demo dataset (`DEMO_SAHYADRI`) with `--reset` flag.
- `scripts/dev-db.ps1`: Isolated local Windows PostgreSQL cluster helper on port `5433`.
- `backend/requirements.txt`: Direct runtime and test Python dependencies (unused `pandas` and `python-multipart` removed).
- `docs/ARCHITECTURE.md`: Internal architecture, authentication/CSRF/rotation flow, and statistical forecasting/capacity formulas.
- `README.md`, `docs/API.md`, `docs/DEPLOYMENT.md`, `.env.example`.

---

## Incomplete / Optional Future Enhancements
- Individual farmer-level collection ledger (`farmers` table) — listed as optional in Part 10 for post-MVP expansion.
- Redis-backed distributed rate limiter for multi-worker production clusters (currently per-process sliding window; reverse-proxy `limit_req` guidance documented in `docs/DEPLOYMENT.md`).
- Production SMTP relay credentials (optional in dev; writes to `backend/.outbox/` when `SMTP_HOST` is unset).

---

## Known Environment Notes
- On this Windows host, `C:` had 0 bytes free, so the workspace, Python `.venv`, PostgreSQL dev cluster (`.local/pgdata` on port `5433`), and frontend packages live on `D:\MILKCAST`.
- `email-validator` rejects special-use `.local` / `.test` domains in `EmailStr`; seeded demo accounts use `@demo.milkcast.org`.

---

## Required Environment Variables (`backend/.env`)
See `.env.example` for full documentation:
`ENVIRONMENT`, `DATABASE_URL`, `TEST_DATABASE_URL`, `JWT_SECRET_KEY`, `JWT_ACCESS_TOKEN_EXPIRE_MINUTES`, `JWT_REFRESH_TOKEN_EXPIRE_DAYS`, `PASSWORD_RESET_TOKEN_EXPIRE_MINUTES`, `FRONTEND_URL`, `BACKEND_URL`, `CORS_ORIGINS`, optional `SMTP_*`.

---

## Commands to Run

```powershell
# 1. Start PostgreSQL (isolated dev cluster on port 5433)
powershell -ExecutionPolicy Bypass -File .\scripts\dev-db.ps1 start

# 2. Run migrations & seed demo data (from D:\MILKCAST\backend)
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe ..\scripts\seed_demo.py --reset

# 3. Start Backend API (http://127.0.0.1:8000, Swagger at /docs)
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000

# 4. Start Frontend Dev Server (http://127.0.0.1:5173, from D:\MILKCAST\frontend)
npm run dev
```

---

## Test Results

- **Backend Pytest (`backend\.venv\Scripts\pytest.exe -v` against PostgreSQL `milkcast_test`):**
  - **19 passed, 0 failed** (`test_agritech_operations.py`, `test_auth.py`, `test_centres_users.py`, `test_collections.py`, `test_forecasting.py`, `test_capacity_alerts.py`, `test_dashboard_security.py`, `test_reports_settings_audit.py`).
- **Frontend Vitest (`npm test`):**
  - **4 test files, 18 tests passed, 0 failed** (`formatters.test.js`, `errors.test.js`, `LoginPage.test.jsx`, `RoleAccess.test.jsx`).
- **Frontend Production Build (`npm run build`):**
  - Succeeded cleanly (`dist/index.html`, CSS & JS bundles emitted with exit code 0).
- **Live Browser E2E Verification (`http://127.0.0.1:5173`):**
  - Verified Admin (`/admin/*`), Procurement Manager (`/manager/*`), and Operator (`/centre/*`) role logins, navigation separation, KPIs & Village Society charts, Village Societies CRUD, Seasonal Intelligence, Union & Society forecast rollups (`SEASONAL_MULTI_FACTOR`), Surplus & Shortfall analysis, Transportation fleet & evacuation estimates, Processing & Inventory, Early Monsoon 7-step surge simulation, Reports (13 types), Settings, and Operator forecasting/collection flows with zero HTTP 403/404/422/5xx errors.

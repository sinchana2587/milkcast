# MILKCAST Development Status

Last updated: 2026-12-10

## Completed Features

### Database & Migrations (PostgreSQL + Alembic)
- Normalized 15-table PostgreSQL schema (`organizations`, `organization_settings`, `users`, `collection_centres`, `milk_collections`, `collection_corrections`, `capacity_snapshots`, `forecast_runs`, `forecasts`, `forecast_evaluations`, `alerts`, `audit_logs`, `auth_sessions`, `refresh_tokens`, `password_reset_tokens`).
- Enforced foreign keys, unique constraints (`organizations.code`, `users.email`, `(organization_id, centre_code)`, `(centre_id, collection_date, shift)`), partial unique active-alert index (`uq_alerts_active_dedup`), non-negative checks, and query indexes.
- Alembic initial migration (`cd32dee8930d_initial_schema.py`) applied cleanly.

### Authentication, Sessions & Security
- Argon2id password hashing (`argon2-cffi`) with timing-equalized verification and 10+ char letter+digit policy.
- Short-lived JWT access tokens (`PyJWT`) + HttpOnly refresh cookie (`mc_refresh`) with token rotation and reuse/replay detection that revokes the compromised session.
- Double-submit CSRF verification (`mc_csrf` cookie + `X-CSRF-Token` header) on refresh & logout.
- Single-use expiring SHA-256 hashed password reset tokens (SMTP or dev `.outbox/`).
- Account lockout after repeated failed logins, per-IP/email sliding-window rate limiting, forced password change for new operators (`must_change_password`), and session invalidation on deactivation/password change.
- Strict backend multi-tenant (`organization_id`) and role/centre (`ADMIN` vs `OPERATOR`) isolation across every route; `extra="forbid"` on Pydantic inputs.
- Audit logging for security and operational mutations without exposing secrets.

### Core Domain Modules & APIs (`/api/v1`)
- **Centres & Users:** Full CRUD, activation/deactivation, operator creation, centre assignment, admin-issued single-use reset link.
- **Milk Collections:** Shift-level (`MORNING`/`EVENING`) collection entry with duplicate prevention (`409 DUPLICATE_COLLECTION`), genuine zero support, backdate/future-date validation, authorized admin correction workflow with immutable `CollectionCorrection` history, summary statistics, and formula-safe CSV export.
- **Statistical Forecasting:** `COMPARABLE_DAY_AVG`, `ROLLING_AVG`, `WEEKDAY_ADJUSTED_ROLLING`, shift-wise + `DAILY` aggregation, missing vs genuine-zero distinction, outlier checks, explicit fallback labelling without fabricated confidence intervals, and chronological walk-forward backtest (`MAE`, `WAPE`, `bias_pct`) including optional evaluation-only `RANDOM_FOREST` (`scikit-learn`).
- **Capacity Intelligence:** `Available = Installed - Occupied - Unavailable`, zero/negative available capacity guards, snapshot staleness/missing detection (`VALID`/`STALE`/`MISSING` — never assuming missing capacity is free), configurable risk thresholds (`NORMAL`, `WARNING`, `HIGH_RISK`, `OVER_CAPACITY`, `UNKNOWN`), and historical capacity trends.
- **Alerts & Anomaly Detection:** Deterministic generation for capacity warnings, over-capacity risk, missing capacity data, missing collections, unusual increase/decrease, sustained trend, and high forecast uncertainty, with active alert deduplication and `OPEN -> ACKNOWLEDGED -> RESOLVED` workflow.
- **Dashboard, Reports & Settings:** Role-scoped overview KPIs, Recharts analytics endpoints, 8 backend report types with CSV export, audit log viewer, and configurable organization thresholds/timezones.

### Frontend (`frontend/`)
- React 19 + Vite + Tailwind CSS v4 enterprise SaaS UI with `#14283D` navy sidebar, `#159B91` teal primary actions, responsive layout, in-memory token management, single-flight refresh interceptor, strict Admin (`/admin/*`) and Operator (`/centre/*`) navigation separation, and `DEMONSTRATION DATA` indicator for demo organizations.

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
  - **17 passed, 0 failed** (`test_auth.py`, `test_centres_users.py`, `test_collections.py`, `test_forecasting.py`, `test_capacity_alerts.py`, `test_dashboard_security.py`, `test_reports_settings_audit.py`).
- **Frontend Vitest (`npm test`):**
  - **4 test files, 17 tests passed, 0 failed** (`formatters.test.js`, `errors.test.js`, `LoginPage.test.jsx`, `RoleAccess.test.jsx`).
- **Frontend Production Build (`npm run build`):**
  - Succeeded cleanly (`dist/index.html`, CSS & JS bundles emitted with exit code 0).
- **Live Browser E2E Verification (`http://127.0.0.1:5173`):**
  - Verified Admin login, KPI cards, all charts, centre detail, forecast generation & chronological evaluation, capacity intelligence, alert acknowledgement, reports, user management, audit logs, settings, logout, Operator login, operator route/nav isolation, and direct admin-URL redirect block.

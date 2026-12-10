# MILKCAST Developer Architecture & Business Logic Guide

This document explains how MILKCAST is structured internally, the exact mathematical rules used by the forecasting and capacity engines, and the security invariants preserved across endpoints.

---

## 1. Backend Architecture (`backend/app/`)

```
app/
  main.py                  # FastAPI entry point, CORS, exception handlers, /health
  core/                    # Environment configuration (config.py) & JSON error envelopes (errors.py)
  database/                # SQLAlchemy 2.0 engine & request-scoped session dependency
  models/                  # 21 PostgreSQL ORM tables (core, operations, agritech, security)
  schemas/                 # Pydantic v2 request/response models (extra="forbid" on inputs)
  security/                # Argon2id + PyJWT (crypto.py), RBAC/tenant deps (ADMIN, PROCUREMENT_MANAGER, OPERATOR)
  services/
    audit.py               # Structured non-secret audit logger
    email.py               # SMTP reset email delivery or dev .outbox/ writer
    queries.py             # Shared forecast deduplication, actual intake lookup, session revocation
    serializers.py         # Single-source ORM -> Pydantic response serializers
    weather.py             # Open-Meteo daily sync & offline API_UNAVAILABLE fallback
    seasonal.py            # THI heat-stress, monsoon turning-point & illustrative reference context
    planning.py            # Processing plant inventory, tanker requirements & surplus/shortfall analysis
    dashboard.py           # Dashboard KPIs, society contributions, comparison, trends & outlook
    reports.py             # Dispatch-table builders for 13 union & operational reports
  forecasting/engine.py    # Seasonal multi-factor + baseline models, monsoon simulator & backtests
  capacity/service.py      # Available capacity, utilization %, staleness & risk classification
  alerts/service.py        # Deterministic risk/anomaly/missing-entry alerts with deduplication
  routes/                  # Thin HTTP handlers delegating domain work to services/
  utils/                   # Timezone helpers, whitelisted sorting, pagination, CSV formula-safe export
```

### Multi-Tenant & Role Isolation
- Every domain row is scoped by `organization_id` derived strictly from the authenticated `User` ORM record (`deps.py`), never from request payloads.
- `get_authorized_centre` verifies both `centre.organization_id == user.organization_id` and `user.centre_id == centre.id` for `OPERATOR` accounts.
- `resolve_operator_centre_id` prevents operators from submitting records on behalf of any centre other than their assigned centre.

---

## 2. Authentication, Refresh Rotation & CSRF Flow

1. **Login (`POST /api/v1/auth/login`):**
   - Enforces per-IP and per-email sliding-window rate limits and account lockout (`MAX_FAILED_LOGINS`).
   - Verifies passwords with Argon2id (`_DUMMY_HASH` timing equalization prevents email enumeration).
   - Creates an `AuthSession` + hashed `RefreshToken` (`SHA-256`), issues a short-lived JWT access token (kept **only in React memory**), sets `HttpOnly` cookie `mc_refresh` (path `/api/v1/auth`), and sets readable cookie `mc_csrf` for double-submit CSRF verification.
2. **Refresh (`POST /api/v1/auth/refresh`):**
   - Requires `mc_csrf` cookie matching the `X-CSRF-Token` request header (`secrets.compare_digest`).
   - Rotates the refresh token on every call (`used_at` + `replaced_by_id`).
   - **Replay detection:** Presenting an already-used or revoked token immediately revokes the entire `AuthSession` and records a `REFRESH_TOKEN_REUSE` audit event.
3. **Session Invalidation:**
   - `revoke_user_sessions` (`app/services/queries.py`) atomically revokes `AuthSession` + `RefreshToken` rows on password change (excluding current session), password reset, and administrator deactivation.

---

## 3. Statistical Forecasting Formulas (`backend/app/forecasting/engine.py`)

No generative AI or LLM calls exist. Missing collection days are absent from history tuples and are **never imputed as `0.0`**; genuine `0.0` submissions remain included.

1. **`COMPARABLE_DAY_AVG` (Default):**
   - Takes the last `comparable_weeks` observations for the same `(centre_id, shift)` whose weekday matches `target_date.weekday()`.
   - When `len(comp) >= min_observations`, returns the arithmetic mean plus an 80% Student-t prediction interval (`predicted +- t_0.90,df * s * sqrt(1 + 1/n)`).
   - When comparable weekday observations are scarce, falls back to the trailing `rolling_window_days` mean, setting `is_fallback=True` and omitting confidence bounds rather than fabricating intervals.
2. **`ROLLING_AVG`:**
   - Unweighted arithmetic mean of the trailing `rolling_window_days` observations.
3. **`WEEKDAY_ADJUSTED_ROLLING`:**
   - Computes `recent_rolling_mean * clamp(weekday_avg / overall_avg, 0.5, 2.0)`. Falls back to rolling average when weekday history is insufficient.
4. **Daily Totals & Edge Cases:**
   - `DAILY` forecast = `MORNING + EVENING`, with combined variance `sqrt(se_m^2 + se_e^2)`. If only one shift has history, `DAILY` is labelled `is_fallback=True` with an explicit warning.
5. **Chronological Walk-Forward Evaluation (`evaluate_methods_chronological`):**
   - Strictly ensures only collections with `collection_date < target_date` are visible when evaluating each target date `t` (never randomly shuffling future data).
   - Supports optional `RANDOM_FOREST` (`scikit-learn`) for side-by-side backtesting once `>= 20` chronological records exist.
   - Reports `MAE = sum(|actual - predicted|) / n`, `WAPE = (sum(|actual - predicted|) / sum(actual)) * 100`, and `Bias % = (sum(predicted - actual) / sum(actual)) * 100`.

---

## 4. Capacity Intelligence & Deterministic Alerts

- **Available Capacity:** `Available = Installed - Occupied - Unavailable` (`capacity/service.py`).
- **Utilization %:** `(Predicted / Available) * 100` (with explicit guards when `Available <= 0` so division by zero never occurs).
- **Snapshot Freshness:** If no capacity snapshot exists (`MISSING`) or its age exceeds `capacity_snapshot_max_age_hours` (`STALE`), available capacity is `None`, risk is classified `UNKNOWN`, and a `CAPACITY_DATA_UNAVAILABLE` alert is generated (missing capacity is never assumed free).
- **Alert Deduplication:** `alerts/service.py` computes a deterministic `dedup_key` (e.g., `cap-over:{centre_id}:{target_date}`) and increments `occurrence_count` on existing non-`RESOLVED` alerts instead of creating duplicate active rows.

---

## 5. Frontend Structure (`frontend/src/`)

- **`hooks/useCentresList.js`:** Shared hook loading centre selector options once for admin filters and modals (no-op for operators).
- **`components/ui/FormAlert.jsx`:** Shared inline error banner used across forms and modals.
- **Modular Feature Folders (`pages/`):** Large multi-workflow views (`forecasts/`, `users/`, `collections/`, `capacity/`, `centres/`, `alerts/`, `dashboard/`) separate drawers, modals, and chart sub-views from top-level page state and routing.
- **Client Auth Handling (`services/api.js`):** Keeps access tokens in module memory only, injects `X-CSRF-Token`, deduplicates concurrent refresh requests (`refreshPromise`), and handles CSV blob downloads safely.

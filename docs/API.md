# MILKCAST REST API Contract (v1)

Base URL: `/api/v1` (the Vite dev server proxies `/api` → `http://127.0.0.1:8000`).
Interactive documentation: `http://localhost:8000/docs` (Swagger) and `/redoc`.
Request/response models live in `backend/app/schemas/*.py`.

## Conventions

* JSON everywhere. Dates are ISO `YYYY-MM-DD`; timestamps are ISO-8601 UTC (`2026-12-09T10:00:00Z`).
* All volumes are **litres** (`*_l`, `*_litres`).
* Protected endpoints require `Authorization: Bearer <access_token>`.
* Request bodies reject unknown fields (`organization_id`, `role`, ... are never accepted from clients).
* Errors:
  ```json
  {"error": {"code": "DUPLICATE_COLLECTION", "message": "Human readable", "details": null}}
  ```
  Validation errors (422) have `details: [{"field": "quantity_l", "message": "...", "type": "..."}]`.
  Important codes: `UNAUTHENTICATED`, `TOKEN_EXPIRED` (401 → call refresh), `INVALID_TOKEN`, `SESSION_REVOKED`,
  `PASSWORD_CHANGE_REQUIRED` (403), `FORBIDDEN`, `NOT_FOUND`, `CONFLICT`, `DUPLICATE_COLLECTION`, `VALIDATION_ERROR`,
  `RATE_LIMITED` (429), `ACCOUNT_LOCKED`, `INVALID_CREDENTIALS`, `CSRF_FAILED`, `DATABASE_UNAVAILABLE` (503), `INTERNAL_ERROR`.
* Paginated list response: `{"items": [...], "total": 42, "page": 1, "page_size": 20, "pages": 3}`.
  Query: `page` (1-based), `page_size` (≤100), `sort_by`, `sort_dir` (`asc`|`desc`).

## Authentication & sessions

* `POST /auth/login` `{email, password, remember}` → `TokenResponse {access_token, token_type, expires_in, user: UserMe}`.
  Sets HttpOnly `mc_refresh` cookie (path `/api/v1/auth`) and readable `mc_csrf` cookie.
* `POST /auth/refresh` (no body). Requires header `X-CSRF-Token: <value of mc_csrf cookie>`. Rotates the refresh
  cookie, returns `TokenResponse`. Reuse of an already-rotated refresh token revokes the whole session.
* `POST /auth/logout` (requires `X-CSRF-Token`) → 204. Revokes session, clears cookies.
* `GET /auth/me` → `UserMe {id, name, email, phone, role: "ADMIN"|"PROCUREMENT_MANAGER"|"OPERATOR", organization{id,name,code,is_demo}, centre{id,name,centre_code,is_active}|null, must_change_password, last_login_at}`.
* `PUT /auth/me` `{name, phone}` → `UserMe`.
* `POST /auth/change-password` `{current_password, new_password}` → `{message}`; revokes other sessions; returns a fresh `TokenResponse` in field-compatible form.
* `POST /auth/forgot-password` `{email}` → always `{message}` (no account enumeration). In development without SMTP the
  reset e-mail is written to `backend/.outbox/` (never logged in production).
* `POST /auth/reset-password` `{token, new_password}` → `{message}`.
* When `must_change_password` is true every endpoint except `/auth/me`, `/auth/change-password`, `/auth/logout` returns 403 `PASSWORD_CHANGE_REQUIRED`.

Password policy: ≥10 chars, at least one letter and one digit.

## Village Societies (`societies.py`)

* `GET /societies?q=&is_active=&page=&page_size=` → `Page[SocietyOut]`.
* `POST /societies` (ADMIN) `SocietyCreate` → `201 SocietyOut`.
* `GET /societies/{id}` → `SocietyOut`.
* `PUT /societies/{id}` (ADMIN) `SocietyUpdate` → `SocietyOut`.
* `PATCH /societies/{id}/status` (ADMIN) `{is_active}` → `SocietyOut`.

## Centres

* `GET /centres?q=&is_active=&district=&state=&page=&page_size=&sort_by=name|centre_code|installed_capacity_l|created_at|district&sort_dir=` → `Page[CentreOut]` (operators: only their centre; includes optional `society_id`, `processing_plant_id`, `route_name`, `daily_collection_limit_l`).
* `POST /centres` (ADMIN) `CentreCreate` → 201 `CentreOut`. Duplicate code → 409.
* `GET /centres/{id}` → `CentreOut` (with `operators`).
* `PUT /centres/{id}` (ADMIN) `CentreUpdate` → `CentreOut`.
* `PATCH /centres/{id}/status` (ADMIN) `{is_active}` → `CentreOut`.
* `GET /centres/{id}/collections` → same as `GET /collections?centre_id={id}`.
* `GET /centres/{id}/forecast?start_date=&end_date=` → `{centre_id, forecasts: ForecastOut[] (latest per date/shift)}`.
* `GET /centres/{id}/capacity?target_date=` → `CentreCapacity` (see Capacity).

## Collections

* `GET /collections?centre_id=&shift=&start_date=&end_date=&q=&page=&page_size=&sort_by=collection_date|quantity_l|shift|centre_name|created_at&sort_dir=` → `Page[CollectionOut]`.
* `POST /collections` `CollectionCreate {centre_id?, collection_date, shift, quantity_l, farmer_count?, contributing_farmer_count?, fat_pct?, snf_pct?, notes?}` → 201 `CollectionOut`.
  Operators: `centre_id` may be omitted (derived from assignment); a different centre → 403.
  Future date → 422; operator back-dating beyond setting → 422; inactive centre → 409; duplicate → 409 `DUPLICATE_COLLECTION` with `details.existing_id`.
* `POST /collections/import` (ADMIN / PROCUREMENT_MANAGER) `CollectionImportRequest {csv_text, skip_duplicates}` → `{created_count, skipped_count, errors[]}`.
* `GET /collections/{id}` → `CollectionDetail` (includes `corrections[]`).
* `PUT /collections/{id}` (ADMIN) `CollectionCorrect {quantity_l, farmer_count?, notes?, reason}` → `CollectionDetail` (correction history + audit).
* `GET /collections/summary?centre_id=&start_date=&end_date=&shift=` → `CollectionSummary {total_l, morning_l, evening_l, record_count, days_with_data, average_daily_l, max_daily_l, max_daily_date, daily:[{date, morning_l, evening_l, total_l, record_count}]}` (`morning_l`/`evening_l` null when not recorded — missing ≠ zero).
* `GET /collections/export?centre_id=&shift=&start_date=&end_date=` → `text/csv` attachment.

## Forecasts

Methods: `SEASONAL_MULTI_FACTOR`, `COMPARABLE_DAY_AVG` (default), `ROLLING_AVG`, `WEEKDAY_ADJUSTED_ROLLING`. `RANDOM_FOREST` = evaluation only.

* `POST /forecasts/generate` (ADMIN / PROCUREMENT_MANAGER) `{centre_ids?, start_date?, horizon_days (1-30, default 7), method?}` →
  201 `ForecastGenerateResponse {run_id, generated_at, method, start_date, horizon_days, forecasts: ForecastOut[], skipped:[{centre_id, centre_name, target_date, shift, reason}], alerts_created, alerts_updated}`.
  Each forecast row includes `shift` (`MORNING` | `EVENING` | `DAILY`), human-readable `explanation`, and `details.factors`.
* `GET /forecasts?centre_id=&start_date=&end_date=&shift=&latest_only=true&page=&page_size=` → `Page[ForecastOut]` (with `actual_litres` when an actual exists).
* `GET /forecasts/hierarchy?days=7` → `{start_date, end_date, union_daily[], by_society[]}` (union & society rollups).
* `POST /forecasts/simulate-monsoon` (ADMIN / PROCUREMENT_MANAGER) `MonsoonScenarioRequest {centre_id?, horizon_days, simulated_rainfall_spike_mm, simulated_fodder_status?, ...}` → baseline vs simulated surge series without altering persisted records.
* `GET /forecasts/{id}` → `ForecastOut` (details include `observations[]`, `method_explanation`, `factors[]`, `warnings[]`).
* `GET /forecasts/performance?days=30&centre_id=` → `{period_start, period_end, observation_count, mae, wape, bias_pct, mean_error, by_centre:[...], series:[...], latest_evaluations: EvaluationOut[], note}`.
* `POST /forecasts/evaluate` (ADMIN / PROCUREMENT_MANAGER) `ForecastEvaluateRequest {start_date, end_date, centre_ids?, methods[]}` → `{results: EvaluationOut[], skipped:[{model_name, reason}]}`.
* `GET /forecasts/evaluations?page=&page_size=` → `Page[EvaluationOut]`.

## Seasonal & Environmental Intelligence (`environment.py`)

* `GET /environment?days=30&centre_id=` → weather (`OBSERVED` vs `FORECAST`), monsoon summary, turning-point flag, THI heat stress & missing-data notes.
* `POST /environment/weather/sync` (ADMIN / PROCUREMENT_MANAGER) → syncs Open-Meteo weather daily or reports `API_UNAVAILABLE` offline fallback.
* `POST /environment/weather` / `POST /environment/observations` → log local weather, fodder (`ADEQUATE`/`LIMITED`/`SHORTAGE`), herd health & lactation summaries.
* `GET /environment/reference-context` → strictly non-live illustrative KMF / MyMUL reference context.

## Surplus, Shortfall, Tankers & Processing (`planning.py`)

* `GET /planning/surplus?target_date=` / `GET /planning/shortfall?target_date=` → `{predicted_l, available_chilling_l, commitment_l, potential_surplus_l, potential_shortfall_l, estimated_additional_tankers, excess_powder_risk, recommendations[]}`.
* `GET /planning/commitments`, `POST /planning/commitments` (ADMIN / PROCUREMENT_MANAGER).
* `GET /transport/tankers`, `POST /transport/tankers` (ADMIN), `GET /transport/requirements?target_date=`, `POST /transport/assignments` (ADMIN / PROCUREMENT_MANAGER).
* `GET /processing/plants`, `POST /processing/plants` (ADMIN), `GET /processing/overview`, `GET /inventory`, `POST /inventory` (ADMIN / PROCUREMENT_MANAGER).

## Capacity

`CentreCapacity`:
```json
{"centre_id": 1, "centre_name": "...", "centre_code": "...", "installed_capacity_l": 5000,
 "snapshot": SnapshotOut|null, "snapshot_status": "VALID"|"STALE"|"MISSING", "snapshot_age_hours": 3.2,
 "occupied_capacity_l": 1200|null, "unavailable_capacity_l": 0|null, "available_capacity_l": 3800|null,
 "target_date": "2026-12-10", "forecast_id": 12|null, "predicted_milk_l": 3100|null, "capacity_basis": "DAILY",
 "utilization_pct": 81.6|null, "excess_l": 0|null, "risk_level": "NORMAL"|"WARNING"|"HIGH_RISK"|"OVER_CAPACITY"|"UNKNOWN",
 "risk_reason": "..."}
```
* `GET /capacity/overview?target_date=` → `{target_date, total_installed_l, total_available_l, total_occupied_l, total_unavailable_l, total_predicted_l, centres_total, centres_with_capacity_data, centres_missing_capacity, centres_with_forecast, risk_counts:{NORMAL, WARNING, HIGH_RISK, OVER_CAPACITY, UNKNOWN}, thresholds:{warning_threshold_pct, high_risk_threshold_pct, over_capacity_threshold_pct, capacity_basis, capacity_snapshot_max_age_hours}}` (`total_available_l` sums only valid snapshots).
* `GET /capacity/centres?target_date=` → `{target_date, items: CentreCapacity[]}`.
* `POST /capacity/snapshot` `SnapshotCreate {centre_id?, occupied_capacity_l, unavailable_capacity_l, installed_capacity_l?, snapshot_time?, notes?}` → 201 `SnapshotOut` (operators: own centre only). occupied + unavailable > installed → 422.
* `GET /capacity/history/{centre_id}?start_date=&end_date=` → `{centre_id, items: SnapshotOut[], trend:[{date, available_capacity_l, occupied_capacity_l, predicted_milk_l, actual_milk_l, utilization_pct}]}`.

## Alerts

Types: `CAPACITY_WARNING`, `OVER_CAPACITY_RISK`, `POTENTIAL_SURPLUS`, `POTENTIAL_SHORTFALL`, `MONSOON_TRANSITION`, `FODDER_SHORTAGE`, `HERD_HEALTH_CONCERN`, `WEATHER_DATA_UNAVAILABLE`, `UNUSUAL_INCREASE`, `UNUSUAL_DECREASE`, `UNUSUAL_TREND`, `MISSING_COLLECTION`, `HIGH_FORECAST_UNCERTAINTY`, `CAPACITY_DATA_UNAVAILABLE`.
Severities: `INFO`, `WARNING`, `HIGH`, `CRITICAL`. Statuses: `OPEN`, `ACKNOWLEDGED`, `RESOLVED`.

* `GET /alerts?status=&severity=&type=&centre_id=&start_date=&end_date=&page=&page_size=&sort_by=created_at|severity&sort_dir=` → `Page[AlertOut]`.
* `GET /alerts/summary` → `{open, acknowledged, resolved_last_7_days, by_severity:{...}, by_type:{...}}` (active only).
* `GET /alerts/{id}` → `AlertOut`.
* `PATCH /alerts/{id}` (ADMIN / PROCUREMENT_MANAGER) `{status: "ACKNOWLEDGED"|"RESOLVED", note?}` → `AlertOut`. Invalid transitions → 409.
* `POST /alerts/evaluate` (ADMIN / PROCUREMENT_MANAGER) `{target_date?, centre_ids?}` → `{target_date, created, updated, alerts: AlertOut[]}`.

## Dashboard (operators receive data scoped to their centre)

* `GET /dashboard/overview` → `{today, tomorrow, generated_at, kpis:{..., yesterday_collection_l, week_avg_collection_l, month_avg_collection_l, active_societies, active_farmers_total, capacity_utilization_pct, potential_surplus_l, potential_shortfall_l, high_risk_alerts, monsoon_status, turning_point_detected}, highest_risk, recent_alerts, recent_collections, missing_entries, open_alerts}`.
* `GET /dashboard/society-contributions?start_date=&end_date=` → `{start_date, end_date, items:[{society_id, society_code, society_name, total_l}]}`.
* `GET /dashboard/centre-comparison?start_date=&end_date=` → `{start_date, end_date, items:[{centre_id, centre_name, centre_code, total_l, morning_l, evening_l, average_daily_l, days_with_data, installed_capacity_l}]}`.
* `GET /dashboard/forecast-performance?days=14&centre_id=` → `{series:[{date, actual_l, predicted_l, lower_l, upper_l}], metrics:{observation_count, mae, wape, bias_pct}}`.
* `GET /dashboard/collection-trends?start_date=&end_date=&centre_id=` → `{series:[{date, morning_l, evening_l, total_l}], rolling_7_day:[{date, value}]}`.
* `GET /dashboard/capacity-risk?target_date=` → `{target_date, items: CentreCapacity[]}`.
* `GET /dashboard/forecast-outlook?days=7&centre_id=` → `{series:[{date, predicted_l, morning_l, evening_l, lower_l, upper_l, centres_covered}], generated_at}`.

## Reports (ADMIN / PROCUREMENT_MANAGER)

Types (13): `daily-procurement`, `weekly-procurement`, `monthly-procurement`, `centre-comparison`, `society-collection`, `actual-vs-forecast`, `forecast-error`, `seasonal-trends`, `capacity-utilization`, `at-risk-centres`, `surplus-shortfall`, `tanker-planning`, `processing-inventory`.

* `GET /reports` → `[{type, title, description}]`.
* `GET /reports/{type}?start_date=&end_date=&centre_id=&shift=` → `{report_type, title, columns:[{key, label, unit}], rows:[{...}], totals:{...}|null, meta:{start_date, end_date, centre, shift, generated_at, organization}}`.
* `GET /reports/{type}/export?...same filters` → `text/csv` attachment (metadata lines, header row with units, data rows, totals row).

## Users (ADMIN)

* `GET /users?q=&role=&is_active=&centre_id=&page=&page_size=&sort_by=name|email|created_at|last_login_at&sort_dir=` → `Page[UserOut]`.
* `POST /users` `{name, email, phone?, role?: "OPERATOR"|"PROCUREMENT_MANAGER", temporary_password, centre_id?}` → 201 `UserOut` (must change password at first login).
* `GET /users/{id}` → `UserOut`. `PUT /users/{id}` `{name, email, phone}` → `UserOut`.
* `PATCH /users/{id}/status` `{is_active}` → `UserOut` (revokes sessions on deactivation; cannot deactivate yourself).
* `POST /users/{id}/assign-centre` `{centre_id|null}` → `UserOut`.
* `POST /users/{id}/reset-password` → `ResetLinkOut {reset_url, expires_at, email_sent, message}` (single-use link shown once to the admin when e-mail is not configured).

## Audit logs (ADMIN)

* `GET /audit-logs?action=&entity_type=&user_id=&start_date=&end_date=&q=&page=&page_size=` → `Page[{id, user_id, user_name, user_email, action, entity_type, entity_id, metadata, ip_address, created_at}]`.
* `GET /audit-logs/actions` → `string[]` distinct actions.

## Settings

* `GET /settings` → `{organization:{id, name, code, contact_email, contact_phone, address, is_demo}, timezone, date_format, volume_unit, warning_threshold_pct, high_risk_threshold_pct, over_capacity_threshold_pct, capacity_basis, capacity_snapshot_max_age_hours, default_forecast_method, comparable_weeks, rolling_window_days, min_observations, uncertainty_cv_pct, anomaly_increase_pct, anomaly_decrease_pct, trend_window_days, trend_change_pct, morning_cutoff_hour, evening_cutoff_hour, operator_backdate_days, missing_lookback_days, today}` (all roles may read).
* `PUT /settings` (ADMIN) `SettingsUpdate` → same shape.

## Health

* `GET /health` → `{status: "ok", database: "ok"|"unavailable", environment}` (unauthenticated, no secrets).

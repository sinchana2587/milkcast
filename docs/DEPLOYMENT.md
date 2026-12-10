# MILKCAST Production Deployment, Security & Backup Guide

## 1. Environment & Security Checklist

Before setting `ENVIRONMENT=production`:

1. **Strong JWT Secret:** Generate at least 48 random bytes:
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(48))"
   ```
   Startup fails automatically if `JWT_SECRET_KEY` is shorter than 32 characters or contains placeholder text.
2. **Strict CORS:** Set `CORS_ORIGINS=https://app.yourunion.org` (wildcard `*` is blocked in production).
3. **HTTPS & Secure Cookies:** Serve behind TLS termination (Nginx, Caddy, or cloud load balancer). With `ENVIRONMENT=production`, `COOKIE_SECURE` defaults to `true`, so refresh and CSRF cookies require HTTPS.
4. **SMTP Configuration:** Configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, and `SMTP_FROM` for password-reset email delivery. Reset tokens are never written to disk or logs in production.
5. **Reverse Proxy Headers:** Run Uvicorn/Gunicorn with `--proxy-headers --forwarded-allow-ips=<proxy-ip>` so client IP rate limiting and audit logs reflect actual client addresses without trusting spoofed headers.
6. **Multi-Worker Rate Limiting:** The built-in sliding-window limiter is per-process. When running multiple Uvicorn workers, enforce request rate limits at the reverse proxy (`limit_req` in Nginx on `/api/v1/auth/login`, `/api/v1/auth/forgot-password`, `/api/v1/auth/reset-password`) or replace `app/security/ratelimit.py` with a shared Redis store.

---

## 2. Production Build & Process Layout

### Frontend Static Build
```bash
cd frontend
npm ci
npm run build
```
Serve `frontend/dist/` via Nginx/Caddy and proxy `/api/` and `/health` to the FastAPI backend.

### Backend Application Server
```bash
cd backend
alembic upgrade head
gunicorn app.main:app \
  --worker-class uvicorn.workers.UvicornWorker \
  --workers 4 \
  --bind 127.0.0.1:8000 \
  --proxy-headers
```

### Example Nginx Configuration (HTTPS)
```nginx
server {
    listen 443 ssl http2;
    server_name app.yourunion.org;

    ssl_certificate     /etc/letsencrypt/live/app.yourunion.org/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/app.yourunion.org/privkey.pem;

    root /var/www/milkcast/frontend/dist;
    index index.html;

    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location /health {
        proxy_pass http://127.0.0.1:8000/health;
    }

    location / {
        try_files $uri $uri/ /index.html;
    }
}
```

---

## 3. PostgreSQL Backup & Restore Guidance

### Automated Daily Logical Backups (`pg_dump`)
Run daily via cron/systemd timer (compressed custom format allows selective table restore):

```bash
pg_dump -h localhost -p 5432 -U milkcast -F c -Z 6 \
  -f "/var/backups/milkcast/milkcast_$(date +%F_%H%M).dump" milkcast
```

Encrypt backups at rest (e.g. GPG or cloud KMS) and copy off-host. Retain at least 30 days of daily dumps and test restores monthly into a staging database.

### Restore Procedure (`pg_restore`)
1. Stop application writes (stop Uvicorn/Gunicorn workers).
2. Create a clean target database or restore into staging first:
   ```bash
   createdb -U milkcast milkcast_restored
   pg_restore -U milkcast -d milkcast_restored --no-owner --exit-on-error milkcast_2026-12-09.dump
   ```
3. Verify row counts (`organizations`, `collection_centres`, `milk_collections`, `forecasts`, `audit_logs`) and run `alembic current`.
4. Point `DATABASE_URL` to the verified restored database and restart workers.

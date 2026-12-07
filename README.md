# AI-Powered University Admission Chatbot (KGiSL Institute of Technology)

AI-Powered University Admission Chatbot built with Flask, PostgreSQL, SQLAlchemy, Flask-Migrate, and Google Gemini (with deterministic database fallback).

---

## Development vs. Production Settings

| Setting | Development (`APP_ENV=development`) | Production (`APP_ENV=production`) |
| :--- | :--- | :--- |
| `SECRET_KEY` | Falls back to a local dev key if unset | **Required** (must be a strong random secret ≥ 32 chars) |
| `DATABASE_URL` | Local PostgreSQL via `src/.env` | **Required** managed PostgreSQL URI |
| `SESSION_COOKIE_SECURE` | Defaults to `false` (allows local HTTP) | Defaults to `true` (enforces HTTPS cookies) |
| `AUTO_CREATE_TABLES` | Defaults to `true` | Recommended `false` (use `flask db upgrade`) |
| `TRUST_PROXY_COUNT` | `0` | Set to `1` (or proxy hops) behind Nginx/Render/Heroku |
| Server | `python src/main.py` (`debug=True`) | `gunicorn` via `Procfile` / `src/wsgi.py` (`debug=False`) |

Local configuration files (`src/.env` and `src/.env.local`) are ignored by Git via `.gitignore` and must never be committed.

---

## Environment Variables

### Core & Security Variables
- `APP_ENV`: Set to `development` locally or `production` in deployment.
- `SECRET_KEY`: Strong random secret key used to sign Flask sessions and CSRF tokens.
- `DATABASE_URL`: PostgreSQL connection string (`postgresql+psycopg://user:password@host:5432/dbname`).
- `SESSION_COOKIE_SECURE`: `true` in HTTPS production deployments (optional override).
- `TRUST_PROXY_COUNT`: Number of reverse proxies in front of the app (`1` on Render/Heroku/Nginx) so rate limiting and HTTPS headers use the real client IP/scheme.

### Admin Authentication Variables
- `ADMIN_USERNAME`: Administrator username for `/login` and `/admin`.
- `ADMIN_PASSWORD_HASH`: Werkzeug password hash generated safely without storing plaintext passwords:
  ```powershell
  .\.venv\Scripts\python.exe -c "import getpass; from werkzeug.security import generate_password_hash; print(generate_password_hash(getpass.getpass('Admin password: ')))"
  ```

### Generate a Strong `SECRET_KEY`
```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
```

### Google Gemini Configuration
- `GEMINI_API_KEY`: Your Google Gemini API key from Google AI Studio (never expose in frontend code or logs).
- `GEMINI_MODEL`: Gemini model identifier (defaults to `gemini-3.8-flash` if omitted).
- `GEMINI_TIMEOUT_SECONDS`: Request timeout in seconds for Gemini API calls (defaults to `15`).

### Rate Limiting & Logging Variables
- `LOG_LEVEL`: Python logging level (`INFO`, `WARNING`, `ERROR`; defaults to `INFO`).
- `RATE_LIMIT_ENABLED`: `true` (default) or `false`.
- `CHAT_RATE_LIMIT_PER_MINUTE`: Max `POST /api/chat` requests per IP per minute (default `20`).
- `RESET_RATE_LIMIT_PER_MINUTE`: Max `POST /api/chat/reset` requests per IP per minute (default `15`).
- `LOGIN_RATE_LIMIT_PER_MINUTE`: Max `POST /login` attempts per IP per minute (default `10`).
- `PUBLIC_READ_RATE_LIMIT_PER_MINUTE`: Max public `GET` API requests per IP per minute (default `60`).

---

## Database Setup & Migrations (New Environment)

1. Provision a PostgreSQL database and set `DATABASE_URL` in your environment (`postgres://` and `postgresql://` URLs are automatically normalized to `postgresql+psycopg://`).
2. Apply Alembic migrations (creates `courses`, `eligibility`, `faqs`, `conversations`, `chat_messages`, and `alembic_version`):
   ```powershell
   $env:PYTHONPATH="src"; $env:AUTO_CREATE_TABLES="false"
   .\.venv\Scripts\python.exe -m flask --app src.app:create_app db upgrade
   ```
   *(On Linux/macOS: `PYTHONPATH=src AUTO_CREATE_TABLES=false flask --app src.app:create_app db upgrade`)*
3. Seed verified KGiSL courses, eligibility records, and FAQs idempotently:
   ```powershell
   .\.venv\Scripts\python.exe src\seed_data.py
   ```

---

## Render Deployment Guide

- **Build Command:**
  ```bash
  pip install -r requirements.txt
  ```
- **Start Command:**
  ```bash
  gunicorn --chdir src wsgi:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 60
  ```
  Do **not** pass `--preload`; each Gunicorn worker imports `wsgi:app` after forking (so database connections are never created in the master process), acquires a PostgreSQL advisory lock, runs explicit `flask_migrate.upgrade()` migrations (failing startup if migrations fail), and seeds initial KGiSL records only after migrations succeed. Set `AUTO_CREATE_TABLES=false` in production.

---

## Startup Commands

### Local Development
```powershell
.\.venv\Scripts\python.exe src\main.py
```

### Production (Linux / Cloud via `Procfile`)
```bash
gunicorn --chdir src wsgi:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 60
```
*(Note: Keep `workers=1` or use an external Redis store if you need global rate-limit counters shared across multiple OS worker processes; with `workers=2 --threads 4`, each worker enforces per-worker in-memory limits safely.)*

---

## Health Monitoring & Testing

- **Health Check Endpoint:** `GET /health`
  - Executes `SELECT 1` against PostgreSQL.
  - Returns `200 OK` (`{"status": "healthy", "database": "connected"}`) when healthy, or `503 Service Unavailable` (`{"status": "unhealthy", "database": "unavailable"}`) if the database is unreachable.
- **Developer Gemini Connectivity Test:**
  ```powershell
  .\.venv\Scripts\python.exe src\test_gemini.py
  ```
- **Automated Test Suite:**
  ```powershell
  .\.venv\Scripts\python.exe -m unittest discover -s tests -v
  ```

---

## Logging & Troubleshooting

- **Missing `SECRET_KEY` or `DATABASE_URL` in production:** `create_app()` raises a startup `RuntimeError` if `APP_ENV=production` without a valid 32+ char `SECRET_KEY` and `DATABASE_URL`.
- **Database connection issues:** Check PostgreSQL reachability, `DATABASE_URL` credentials, and `/health` output; `pool_pre_ping=True` automatically recovers stale connections.
- **Gemini temporary 503 / timeout / quota errors:** Logged safely with status code/error type only (no keys or student messages logged), while `/api/chat` automatically falls back to deterministic PostgreSQL responses.
- **429 Rate limit responses:** Check `Retry-After` response header or tune `*_RATE_LIMIT_PER_MINUTE` environment variables if behind a shared NAT/campus proxy (ensure `TRUST_PROXY_COUNT` matches your proxy hop count).

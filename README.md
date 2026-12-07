# AI-Powered University Admission Chatbot — KGiSL Institute of Technology

[![Python](https://img.shields.io/badge/Python-3.13.5-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.1.0-000000?logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-SQLAlchemy%20%7C%20Alembic-336791?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Google Gemini](https://img.shields.io/badge/AI-Google%20Gemini%20API-4285F4?logo=google&logoColor=white)](https://ai.google.dev/)
[![Render](https://img.shields.io/badge/Deployed%20on-Render-46E3B7?logo=render&logoColor=black)](https://university-admission-chatbot-nmux.onrender.com)

A production-ready, database-grounded **AI University Admission Chatbot** built for **KGiSL Institute of Technology (KiTE)**. The application combines PostgreSQL knowledge retrieval, Google Gemini response generation with deterministic database fallback, session-isolated multi-turn conversation memory, and a CSRF-protected Admin Dashboard.

---

## Live Demo & Deployment Status

- **Live Application:** [https://university-admission-chatbot-nmux.onrender.com](https://university-admission-chatbot-nmux.onrender.com)
- **Health Endpoint:** [https://university-admission-chatbot-nmux.onrender.com/health](https://university-admission-chatbot-nmux.onrender.com/health)
- **Deployment Status:** Live on Render (`gunicorn` + managed PostgreSQL, Python `3.13.5`, automatic Alembic schema migration + advisory-lock startup bootstrap)

---

## Table of Contents

- [Project Overview & Problem Statement](#project-overview--problem-statement)
- [Key Features](#key-features)
- [Technology Stack](#technology-stack)
- [System Architecture](#system-architecture)
- [Project Folder Structure](#project-folder-structure)
- [Database Design & Migrations](#database-design--migrations)
- [Local Installation & Setup](#local-installation--setup)
- [Environment Variables](#environment-variables)
- [Render Deployment Guide](#render-deployment-guide)
- [API Endpoints](#api-endpoints)
- [Screenshots](#screenshots)
- [Testing & Verification](#testing--verification)
- [Future Enhancements](#future-enhancements)
- [Author & Repository](#author--repository)

---

## Project Overview & Problem Statement

Prospective students and parents frequently look across scattered brochures, academic-year circulars, and static web pages for verified details on engineering programmes, community-wise eligibility criteria, required admission documents, fee guidance, hostel/transport facilities, and admissions contacts.

**Challenges addressed by this project:**
- **Static FAQs lack conversational context:** Students often ask follow-up questions (for example, *"What UG courses are available?"* followed by *"Tell me more about the second one"*) without repeating course names.
- **Standalone LLMs risk hallucination:** Pure prompt-only chatbots can fabricate programmes, eligibility cutoffs, or fee structures.
- **Uncontrolled schema startup in multi-worker production:** Concurrent WSGI workers must apply Alembic migrations safely without race conditions or `db.create_all()` drift.

**Solution:** Every student query is first grounded against structured PostgreSQL records (`courses`, `eligibility`, `faqs`) alongside bounded session conversation history (`conversations`, `chat_messages`), sent to Google Gemini with strict grounding instructions, and backed by an automatic deterministic PostgreSQL responder whenever Gemini is unavailable.

---

## Key Features

- **AI-Powered Admission Assistance (Google Gemini):** Integrates the official `google-genai` SDK (`from google import genai`) via `src/services/gemini_service.py` with grounded system prompts (`src/services/prompt_builder.py`) and automatic deterministic PostgreSQL fallback on missing keys, network errors, timeouts, or HTTP 503 responses.
- **Course Information Retrieval:** Searches 16 seeded KGiSL UG, PG, and Ph.D. programmes by exact name, keywords/abbreviations, and programme level (`src/services/retrieval_service.py`).
- **Admission Eligibility Information:** Retrieves community-wise (`OC`, `BC`, `MBC`, `SC/SCA/ST`) eligibility criteria across First-Year UG and Lateral-Entry tracks with official source links.
- **Frequently Asked Questions:** Answers admissions process, contact numbers, campus address, document checklists (First-Year UG, Lateral Entry, ME), scholarships, hostel/transport, placements, and fee queries (preserving historical `2025-26` fee labeling).
- **Multi-Turn Conversation Memory:** Persists session-isolated conversations in PostgreSQL using SHA-256 hashed session tokens (`session_token_hash`) and passes bounded recent context (`MAX_CONTEXT_MESSAGES = 8`) for follow-up and ordinal resolution.
- **New Conversation & Reset Functionality:** Restores active session history across page refreshes (`GET /api/chat/history`) and provides a CSRF-protected reset flow (`POST /api/chat/reset`) to start a fresh thread cleanly.
- **Admin Authentication & Content Management:** Session-authenticated `/login`, `/logout`, and `/admin` dashboard using Werkzeug password hashing, constant-time comparisons, and full CRUD APIs for Courses, Eligibility, and FAQs.
- **PostgreSQL Database Integration:** Uses SQLAlchemy + Flask-Migrate (`psycopg[binary] 3.2.3`) with `pool_pre_ping=True`, `pool_recycle=300`, `postgres://`/`postgresql://` URI normalization (`postgresql+psycopg://`), and idempotent seeding (`src/seed_data.py`).
- **Production Security & Input Validation:**
  - Requires a 32+ character `SECRET_KEY` and `DATABASE_URL` when `APP_ENV=production`.
  - Enforces `HttpOnly`, `SameSite=Lax`, and production `Secure` session cookies, plus `ProxyFix` support.
  - Adds security headers (`Content-Security-Policy`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Strict-Transport-Security`, and `Cache-Control: no-store` on admin/chat-state routes).
  - Applies per-IP sliding-window rate limiting, CSRF protection on admin/logout/reset endpoints, strict payload validation (`MAX_CHAT_MESSAGE_LENGTH = 1000`, `MAX_CONTENT_LENGTH = 1 MB`), and secret-safe error logging.

---

## Technology Stack

| Layer | Technology |
| :--- | :--- |
| **Runtime** | Python `3.13.5` |
| **Backend Framework** | Flask `3.1.0`, Flask-CORS `5.0.0`, `python-dotenv 1.0.1` |
| **Database & ORM** | PostgreSQL, Flask-SQLAlchemy `3.1.1`, `psycopg[binary] 3.2.3` |
| **Migrations** | Flask-Migrate `4.1.0` (Alembic) |
| **AI Integration** | Google Gemini API (`google-genai 3.7.0`, default `gemini-3.8-flash`) |
| **Frontend** | HTML5, CSS3, Vanilla JavaScript (DOM-safe rendering without `innerHTML`) |
| **WSGI Server & Hosting** | Gunicorn `23.0.0`, Render |

---

## System Architecture

```mermaid
flowchart TD
    Browser["Browser Client (index.html, login.html, admin.html)"]
    Gunicorn["Gunicorn Workers (Procfile without --preload)"]
    WSGI["WSGI Entrypoint (src/wsgi.py)"]
    AdvLock["PostgreSQL Advisory Lock + flask_migrate.upgrade + seed_database_if_empty"]
    App["Flask App Factory & Security Middleware (src/app.py, src/auth.py, src/rate_limiter.py)"]
    API["API Blueprint (src/api/index.py)"]
    Retrieval["Retrieval Service (src/services/retrieval_service.py)"]
    Conv["Conversation Service (src/services/conversation_service.py)"]
    Prompt["Prompt Builder (src/services/prompt_builder.py)"]
    Gemini["Gemini Service (src/services/gemini_service.py)"]
    GeminiAPI["Google Gemini API"]
    Fallback["Deterministic PostgreSQL Fallback"]
    Postgres["PostgreSQL Database (courses, eligibility, faqs, conversations, chat_messages, alembic_version)"]

    Gunicorn -->|Imports per worker| WSGI
    WSGI -->|Startup bootstrap| AdvLock
    AdvLock --> Postgres
    Browser -->|HTTPS Requests| Gunicorn
    Gunicorn --> App
    App --> API
    API --> Retrieval
    API --> Conv
    Retrieval --> Postgres
    Conv --> Postgres
    API --> Prompt
    Prompt --> Gemini
    Gemini -->|Primary response| GeminiAPI
    Gemini -->|On error or timeout| Fallback
    API -->|Persist turn| Conv
```

---

## Project Folder Structure

```text
university_admission_chatbot/
├── .gitignore
├── .python-version                  # Pins Python 3.13.5 for Render
├── Procfile                         # Gunicorn start command (no --preload)
├── README.md
├── requirements.txt
├── migrations/
│   ├── alembic.ini
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
│       ├── 76c02c2110c0_add_conversations_and_chat_messages_.py
│       └── 2b4f8c9a1d02_ensure_core_tables.py
├── src/
│   ├── app.py                       # Flask factory, URI normalization, security headers, web routes
│   ├── auth.py                      # Session auth, Werkzeug hash check, CSRF validation
│   ├── db.py                        # SQLAlchemy models (Course, Eligibility, FAQ, Conversation, ChatMessage)
│   ├── main.py                      # Local development runner (127.0.0.1:5000)
│   ├── rate_limiter.py              # Thread-safe per-IP sliding-window rate limiter
│   ├── seed_data.py                 # Idempotent courses, eligibility, and FAQ seeder
│   ├── seed_faqs.py                 # Verified KGiSL FAQ dataset (12 records)
│   ├── test_gemini.py               # Standalone Gemini connectivity check
│   ├── wsgi.py                      # Gunicorn WSGI app + advisory-locked Alembic bootstrap
│   ├── api/
│   │   └── index.py                 # Public, chat memory, and admin CRUD REST endpoints
│   ├── services/
│   │   ├── __init__.py
│   │   ├── conversation_service.py  # Session-isolated multi-turn history & reset logic
│   │   ├── gemini_service.py        # google-genai client wrapper & timeout/error handling
│   │   ├── prompt_builder.py        # Grounded system & user prompt construction
│   │   └── retrieval_service.py     # Intent classification & PostgreSQL keyword retrieval
│   ├── static/
│   │   ├── admin.js                 # Admin dashboard client logic
│   │   ├── script.js                # Chatbot UI, session history load, reset, safe text rendering
│   │   └── style.css                # Responsive chatbot and admin styling
│   └── templates/
│       ├── admin.html
│       ├── index.html
│       └── login.html
└── tests/
    ├── __init__.py
    ├── test_phase7_batch2.py        # Retrieval, grounding, and Gemini fallback tests
    ├── test_phase8_batch1.py        # Multi-turn memory, isolation, and CSRF reset tests
    └── test_phase9_batch1.py        # Security hardening, URI normalization, seed, and WSGI tests
```

*(Local environment files such as `src/.env` and `src/.env.local` are excluded via `.gitignore` and never committed.)*

---

## Database Design & Migrations

### Tables (`src/db.py`)

| Table | Primary Key | Key Columns | Purpose |
| :--- | :--- | :--- | :--- |
| `courses` | `course_id` | `course_name`, `duration`, `description`, `program_level` | UG, PG, and Ph.D. programmes (`16` seeded records) |
| `eligibility` | `eligibility_id` | `program_level`, `admission_type`, `community`, `criteria`, `source_url` | Community-wise admission criteria (`8` seeded records) |
| `faqs` | `faq_id` | `question`, `answer`, `category` | Admission FAQs & contact/fee details (`12` seeded records) |
| `conversations` | `conversation_id` | `session_token_hash` (indexed), `is_active`, `created_at`, `updated_at` | Session-isolated conversation threads |
| `chat_messages` | `message_id` | `conversation_id` (FK -> `conversations.conversation_id`, `CASCADE`), `role`, `content`, `created_at` | Ordered `user` and `assistant` chat messages |

### Alembic Migration History (`migrations/versions/`)

1. **`76c02c2110c0`** (`Add conversations and chat_messages tables`): Creates `conversations` and `chat_messages` along with indexes, guarding against pre-existing tables.
2. **`2b4f8c9a1d02`** (`Ensure core courses, eligibility, and faqs tables exist`): Creates `courses`, `eligibility`, and `faqs` if missing and keeps `downgrade()` non-destructive so existing records are preserved.

### Manual Migration & Seeding Commands

```powershell
# Apply pending Alembic migrations
$env:PYTHONPATH="src"; $env:AUTO_CREATE_TABLES="false"
.\.venv\Scripts\python.exe -m flask --app src.app:create_app db upgrade

# Idempotently populate courses, eligibility, and FAQs
.\.venv\Scripts\python.exe src\seed_data.py
```

*(Linux / macOS equivalent: `PYTHONPATH=src AUTO_CREATE_TABLES=false flask --app src.app:create_app db upgrade`)*

---

## Local Installation & Setup

### Prerequisites
- Python `3.13.5`
- PostgreSQL running locally (or a PostgreSQL connection URI)
- Optional: Google Gemini API key (the chatbot automatically uses deterministic PostgreSQL responses if `GEMINI_API_KEY` is omitted)

### Setup Steps

1. **Clone the repository**
   ```bash
   git clone https://github.com/suryakarthika2912/university-admission-chatbot.git
   cd university-admission-chatbot
   ```

2. **Create a virtual environment and install dependencies**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. **Create local environment configuration (`src/.env` and/or `src/.env.local`)**
   Add placeholder-equivalent local settings using the keys in [Environment Variables](#environment-variables). Generate strong values locally:
   ```powershell
   # Generate SECRET_KEY
   .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"

   # Generate ADMIN_PASSWORD_HASH
   .\.venv\Scripts\python.exe -c "import getpass; from werkzeug.security import generate_password_hash; print(generate_password_hash(getpass.getpass('Admin password: ')))"
   ```

4. **Initialize PostgreSQL schema and seed initial data**
   ```powershell
   $env:PYTHONPATH="src"; $env:AUTO_CREATE_TABLES="false"
   .\.venv\Scripts\python.exe -m flask --app src.app:create_app db upgrade
   .\.venv\Scripts\python.exe src\seed_data.py
   ```

5. **Run the development server**
   ```powershell
   .\.venv\Scripts\python.exe src\main.py
   ```
   Open `http://127.0.0.1:5000` for the chatbot UI or `http://127.0.0.1:5000/admin` for the admin dashboard.

---

## Environment Variables

Configure these variables in `src/.env` / `src/.env.local` locally or in your Render dashboard (example placeholders shown only):

| Variable | Required | Default | Description |
| :--- | :--- | :--- | :--- |
| `APP_ENV` / `FLASK_ENV` | Recommended | `development` | Set to `production` in deployment (`APP_ENV` takes precedence). |
| `SECRET_KEY` | Yes (Prod) | Dev fallback | 32+ character random key for Flask sessions and CSRF tokens. |
| `DATABASE_URL` | Yes (Prod) | — | PostgreSQL URI (`postgres://` and `postgresql://` auto-normalize to `postgresql+psycopg://`). |
| `AUTO_CREATE_TABLES` | Recommended | `true` | Set to `false` in production so schema creation runs strictly via Alembic migrations. |
| `SKIP_DB_BOOTSTRAP` | Optional | `0` | Set to `1` to skip WSGI startup migration/seeding checks (e.g., isolated testing). |
| `SESSION_COOKIE_SECURE` | Optional | `true` (Prod) / `false` (Dev) | Enforces HTTPS-only session cookies. |
| `TRUST_PROXY_COUNT` | Recommended (Prod) | `0` | Number of trusted reverse proxies (`1` on Render) for `ProxyFix`. |
| `ADMIN_USERNAME` | Yes (Admin) | — | Administrator login username (`example_admin`). |
| `ADMIN_PASSWORD_HASH` | Yes (Admin) | — | Werkzeug password hash generated via `generate_password_hash()`. |
| `GEMINI_API_KEY` | Optional | — | Google AI Studio API key (`your-gemini-api-key`). Falls back to DB answers if unset. |
| `GEMINI_MODEL` | Optional | `gemini-3.8-flash` | Gemini model identifier. |
| `GEMINI_TIMEOUT_SECONDS` | Optional | `15` | Timeout in seconds for Gemini requests. |
| `LOG_LEVEL` | Optional | `INFO` | Python logging level (`INFO`, `WARNING`, `ERROR`). |
| `RATE_LIMIT_ENABLED` | Optional | `true` | Enables or disables in-memory per-IP rate limiting. |
| `CHAT_RATE_LIMIT_PER_MINUTE` | Optional | `20` | Max `POST /api/chat` requests per IP per minute. |
| `RESET_RATE_LIMIT_PER_MINUTE` | Optional | `15` | Max `POST /api/chat/reset` requests per IP per minute. |
| `LOGIN_RATE_LIMIT_PER_MINUTE` | Optional | `10` | Max `POST /login` attempts per IP per minute. |
| `PUBLIC_READ_RATE_LIMIT_PER_MINUTE` | Optional | `60` | Max public `GET` API requests per IP per minute. |

---

## Render Deployment Guide

The repository includes [`.python-version`](.python-version) (`3.13.5`) and [`Procfile`](Procfile):

- **Branch:** `main`
- **Build Command:**
  ```bash
  pip install -r requirements.txt
  ```
- **Start Command:**
  ```bash
  gunicorn --chdir src wsgi:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 60
  ```
  Do **not** add `--preload`. Each Gunicorn worker imports `wsgi:app` after forking (preventing database connections in the master process), acquires a PostgreSQL advisory lock (`84729101`), runs `flask_migrate.upgrade()` explicitly (halting startup if migrations fail, with no `db.create_all()` fallback), and executes `seed_database_if_empty()` only after migrations succeed.
- **Required Render Environment Variables:**
  - `APP_ENV=production`
  - `AUTO_CREATE_TABLES=false`
  - `TRUST_PROXY_COUNT=1`
  - `DATABASE_URL` (from your managed Render PostgreSQL instance)
  - `SECRET_KEY` (32+ character random hex string)
  - `ADMIN_USERNAME` and `ADMIN_PASSWORD_HASH`
  - `GEMINI_API_KEY`

*(Note: With `--workers 2 --threads 4`, rate-limiting buckets are enforced in-memory per worker process.)*

---

## API Endpoints

### Web Pages & Operational Routes (`src/app.py`)

| Method | Path | Auth / Protection | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | Session cookie + CSRF seed | Renders the student chatbot interface (`index.html`). |
| `GET` | `/health` | Public | Runs `SELECT 1`; returns `200 {"status": "healthy", "database": "connected"}` or `503`. |
| `GET`, `POST` | `/login` | CSRF + Rate limited (`POST`) | Admin login page and session authentication. |
| `POST` | `/logout` | CSRF protected | Clears the admin session and redirects to `/login`. |
| `GET` | `/admin` | Admin session (`@admin_required`) | Renders the admin management dashboard (`admin.html`). |

### Public & Chat APIs (`src/api/index.py`, prefix `/api`)

| Method | Path | Auth / Protection | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/courses` | Public read rate limit | Lists all programmes ordered by `course_id`. |
| `GET` | `/api/eligibility` | Public read rate limit | Lists all eligibility records ordered by `eligibility_id`. |
| `GET` | `/api/faqs` | Public read rate limit | Lists FAQs (supports optional `?category=` filter). |
| `GET` | `/api/chat/history` | Public read rate limit | Returns active session messages (`messages`) and `csrf_token`. |
| `POST` | `/api/chat` | Chat rate limit | Accepts `{"message": "..."}` (<=1000 chars), retrieves DB context + history, queries Gemini or deterministic fallback, persists turn, returns `user_message` & `bot_response`. |
| `POST` | `/api/chat/reset` | Reset rate limit + CSRF (`X-CSRF-Token`) | Starts a new active conversation for the browser session. |

### Protected Admin APIs (`src/api/index.py`, prefix `/api`)

All admin endpoints require an authenticated admin session (`401` JSON otherwise), and all `POST`/`PUT`/`DELETE` endpoints enforce CSRF token validation (`403` on failure):

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/api/admin/stats` | Returns record counts for `courses`, `eligibility`, and `faqs`. |
| `POST` | `/api/courses` | Creates a new course record. |
| `PUT` | `/api/courses/<int:course_id>` | Updates an existing course record. |
| `DELETE` | `/api/courses/<int:course_id>` | Deletes a course record. |
| `POST` | `/api/eligibility` | Creates a new eligibility record (`source_url` must use `http://` or `https://`). |
| `PUT` | `/api/eligibility/<int:eligibility_id>` | Updates an existing eligibility record. |
| `DELETE` | `/api/eligibility/<int:eligibility_id>` | Deletes an eligibility record. |
| `POST` | `/api/faqs` | Creates a new FAQ record. |
| `PUT` | `/api/faqs/<int:faq_id>` | Updates an existing FAQ record. |
| `DELETE` | `/api/faqs/<int:faq_id>` | Deletes an FAQ record. |

---

## Screenshots

No static screenshot image files are currently stored in the repository. You can explore the live application views directly at **[https://university-admission-chatbot-nmux.onrender.com](https://university-admission-chatbot-nmux.onrender.com)**:
- **Student Chatbot UI (`/`):** Responsive centered chat interface with persistent session history, formatted multi-line bot responses, and **New Conversation** reset (`#reset-chat-btn`).
- **Admin Login (`/login`) & Dashboard (`/admin`):** Session-protected content management interface displaying live counts and CRUD controls for Courses, Eligibility Criteria, and FAQs.

*(If you capture screenshots later, store them under a `docs/` folder and embed them here.)*

---

## Testing & Verification

```powershell
# Run the automated unittest suite (retrieval, multi-turn memory, security headers, rate limiting, WSGI bootstrap)
.\.venv\Scripts\python.exe -m unittest discover -s tests -v

# Check frontend JavaScript syntax
node --check src/static/script.js
node --check src/static/admin.js

# Verify Gemini API connectivity (optional, requires GEMINI_API_KEY)
.\.venv\Scripts\python.exe src\test_gemini.py
```

---

## Future Enhancements

- External Redis-backed rate-limiting store for globally shared limits across multiple Gunicorn workers.
- Semantic/vector search (`pgvector`) alongside keyword retrieval for broader phrasing variations.
- Anonymized query analytics in the Admin Dashboard to highlight common student admission questions.
- Automated CI workflow (GitHub Actions) to run `unittest`, JS syntax checks, and Alembic migration checks on pull requests.

---

## Author & Repository

- **Author:** [suryakarthika2912](https://github.com/suryakarthika2912)
- **GitHub Repository:** [suryakarthika2912/university-admission-chatbot](https://github.com/suryakarthika2912/university-admission-chatbot)

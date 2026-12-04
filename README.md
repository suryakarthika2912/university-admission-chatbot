
# AI-Powered University Admission Chatbot (KGiSL Institute of Technology)

AI-Powered University Admission Chatbot built with Flask, PostgreSQL, SQLAlchemy, and Google Gemini.

## Environment Configuration

Store local secrets in `src/.env` and `src/.env.local` (both are ignored by Git via `.gitignore` and must never be committed).

### Database & Admin Variables
- `DATABASE_URL`: PostgreSQL connection string.
- `SECRET_KEY`: Strong random secret key for Flask session signing.
- `ADMIN_USERNAME`: Administrator username for `/login` and `/admin`.
- `ADMIN_PASSWORD_HASH`: Werkzeug password hash generated with `generate_password_hash`.

### Google Gemini Configuration
- `GEMINI_API_KEY`: Your Google Gemini API key from Google AI Studio (keep secret; never commit or expose in frontend code).
- `GEMINI_MODEL`: Gemini model identifier to use for generation (defaults to `gemini-3.8-flash` if omitted).

Example `src/.env.local` entries (replace placeholders with your own values):

```env
GEMINI_API_KEY=your-gemini-api-key
GEMINI_MODEL=gemini-3.8-flash
```

## Developer Gemini Connectivity Test

Run the developer-only test script from the project root to verify your Gemini API configuration:

```powershell
.\.venv\Scripts\python.exe src\test_gemini.py
```

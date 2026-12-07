
import logging
import os
import secrets
from datetime import timedelta
from urllib.parse import urlparse

from flask import (
    Flask,
    jsonify,
    make_response,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_migrate import Migrate
from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.middleware.proxy_fix import ProxyFix

from auth import (
    admin_required,
    csrf_protected,
    get_csrf_token,
    is_admin_authenticated,
    is_valid_csrf_token,
    verify_admin_credentials,
)
from db import Course, Eligibility, FAQ, db
from api.index import api
from rate_limiter import check_rate_limit
from services.conversation_service import get_or_create_chat_session_token

DEV_FALLBACK_SECRET_KEY = "kgisl-admission-chatbot-dev-fallback-secret-key"

logger = logging.getLogger(__name__)

# Load environment variables from .env (and optional .env.local without altering files)
base_dir = os.path.dirname(os.path.abspath(__file__))
env_path = os.path.join(base_dir, ".env")
env_local_path = os.path.join(base_dir, ".env.local")
load_dotenv(dotenv_path=env_path)
if os.path.exists(env_local_path):
    load_dotenv(dotenv_path=env_local_path, override=True)

migrate = Migrate()


def _is_safe_redirect_url(target):
    """
    Allow only local relative redirect paths to prevent open-redirect attacks.
    """
    if not target or not isinstance(target, str):
        return False
    parsed = urlparse(target)
    return not parsed.scheme and not parsed.netloc and target.startswith("/") and not target.startswith("//")


def _configure_logging():
    """
    Configure application logging safely without leaking sensitive data.
    """
    level_name = (os.getenv("LOG_LEVEL") or "INFO").strip().upper()
    log_level = getattr(logging, level_name, logging.INFO)

    root_logger = logging.getLogger()
    if not root_logger.handlers:
        logging.basicConfig(
            level=log_level,
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        )
    else:
        root_logger.setLevel(log_level)

    # Keep third-party HTTP libraries quiet so request URLs/headers are not logged
    for noisy_logger in ("httpx2", "httpcore2", "urllib3", "google_genai"):
        logging.getLogger(noisy_logger).setLevel(logging.WARNING)


def _is_production_env():
    env = (os.getenv("APP_ENV") or os.getenv("FLASK_ENV") or "development").strip().lower()
    return env == "production"


def normalize_database_uri(db_uri):
    """
    Normalize PostgreSQL connection strings so SQLAlchemy 2.x uses the installed
    psycopg (Psycopg 3) driver even when platforms supply postgres:// or postgresql://.
    """
    uri = (db_uri or "").strip()
    if uri.startswith("postgres://"):
        return "postgresql+psycopg://" + uri[len("postgres://"):]
    if uri.startswith("postgresql://"):
        return "postgresql+psycopg://" + uri[len("postgresql://"):]
    return uri


def create_app():
    """
    Create and configure the Flask application.
    """
    _configure_logging()
    is_production = _is_production_env()

    templates_dir = os.path.join(base_dir, "templates")
    static_dir = os.path.join(base_dir, "static")

    app = Flask(
        __name__,
        template_folder=templates_dir,
        static_folder=static_dir
    )

    # Secret key & environment separation
    configured_secret = (os.getenv("SECRET_KEY") or "").strip()
    if is_production:
        if not configured_secret or configured_secret == DEV_FALLBACK_SECRET_KEY or len(configured_secret) < 32:
            raise RuntimeError(
                "SECRET_KEY must be set to a strong secret (at least 32 characters) in production."
            )
        app.config["SECRET_KEY"] = configured_secret
    else:
        app.config["SECRET_KEY"] = configured_secret or DEV_FALLBACK_SECRET_KEY

    # Session cookie & request payload hardening
    secure_cookie_env = os.getenv("SESSION_COOKIE_SECURE")
    if secure_cookie_env is not None:
        session_cookie_secure = secure_cookie_env.strip().lower() == "true"
    else:
        session_cookie_secure = is_production

    app.config["SESSION_COOKIE_NAME"] = "kgisl_session"
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_SECURE"] = session_cookie_secure
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=2)
    app.config["MAX_CONTENT_LENGTH"] = 1 * 1024 * 1024  # 1 MB max request size

    # Proxy configuration for production deployments behind reverse proxies
    trust_proxy_raw = (os.getenv("TRUST_PROXY_COUNT") or "0").strip()
    try:
        trust_proxy_count = max(0, int(trust_proxy_raw))
    except ValueError:
        trust_proxy_count = 0
    if trust_proxy_count > 0:
        app.wsgi_app = ProxyFix(
            app.wsgi_app,
            x_for=trust_proxy_count,
            x_proto=trust_proxy_count,
            x_host=trust_proxy_count,
        )

    # PostgreSQL configuration & connection pool resilience
    raw_db_uri = (os.getenv("DATABASE_URL") or "").strip()
    if is_production and not raw_db_uri:
        raise RuntimeError("DATABASE_URL must be configured in production.")

    db_uri = normalize_database_uri(raw_db_uri)
    app.config["SQLALCHEMY_DATABASE_URI"] = db_uri
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    if db_uri and not db_uri.startswith("sqlite"):
        app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
            "pool_pre_ping": True,
            "pool_recycle": 300,
        }

    # Initialize database, migrations, and blueprints
    db.init_app(app)
    migrate.init_app(app, db, directory=os.path.join(os.path.dirname(base_dir), "migrations"))
    app.register_blueprint(api)
    if os.getenv("AUTO_CREATE_TABLES", "true").lower() == "true":
        with app.app_context():
            db.create_all()

    @app.context_processor
    def inject_security_helpers():
        return {"csrf_token": get_csrf_token}

    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=()",
        )
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; base-uri 'self'; "
            "form-action 'self'; frame-ancestors 'none'",
        )
        if request.is_secure or is_production:
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )

        if request.path in ("/admin", "/login", "/logout") or request.path.startswith(
            ("/api/admin/", "/api/chat/history", "/api/chat/reset")
        ):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response.headers["Pragma"] = "no-cache"
        return response

    @app.route("/")
    def home():
        get_or_create_chat_session_token()
        get_csrf_token()
        return render_template("index.html")

    @app.route("/health")
    def health():
        try:
            db.session.execute(text("SELECT 1"))
            return jsonify({"status": "healthy", "database": "connected"}), 200
        except SQLAlchemyError as exc:
            logger.error("Health check database failure: %s", type(exc).__name__)
            return jsonify({"status": "unhealthy", "database": "unavailable"}), 503

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "GET":
            if is_admin_authenticated():
                return redirect(url_for("admin_dashboard"))
            # Ensure a CSRF token exists in session before rendering the login form
            get_csrf_token()
            logged_out = request.args.get("logged_out") == "1"
            next_url = request.args.get("next", "")
            return render_template(
                "login.html",
                logged_out=logged_out,
                next_url=next_url if _is_safe_redirect_url(next_url) else "",
            )

        limited_resp = check_rate_limit("login", "LOGIN_RATE_LIMIT_PER_MINUTE", 10)
        if limited_resp is not None:
            return limited_resp

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        next_url = request.form.get("next", "")

        if not is_valid_csrf_token():
            get_csrf_token()
            return make_response(
                render_template(
                    "login.html",
                    error="Invalid or expired security token. Please try signing in again.",
                    username=username,
                    next_url=next_url if _is_safe_redirect_url(next_url) else "",
                ),
                403,
            )

        is_valid, error_msg = verify_admin_credentials(username, password)
        if not is_valid:
            return make_response(
                render_template(
                    "login.html",
                    error=error_msg,
                    username=username,
                    next_url=next_url if _is_safe_redirect_url(next_url) else "",
                ),
                401,
            )

        # Regenerate session state and CSRF token on login
        session.clear()
        session.permanent = True
        session["admin_logged_in"] = True
        session["admin_username"] = username
        session["csrf_token"] = secrets.token_urlsafe(32)

        if _is_safe_redirect_url(next_url):
            return redirect(next_url)
        return redirect(url_for("admin_dashboard"))

    @app.route("/logout", methods=["POST"])
    @csrf_protected
    def logout():
        session.clear()
        return redirect(url_for("login", logged_out="1"))

    @app.route("/admin", methods=["GET"])
    @admin_required
    def admin_dashboard():
        try:
            total_courses = Course.query.count()
            total_eligibility = Eligibility.query.count()
            total_faqs = FAQ.query.count()
        except SQLAlchemyError as exc:
            logger.error("Failed to load admin dashboard counts: %s", type(exc).__name__)
            return make_response("Service temporarily unavailable.", 503)

        return render_template(
            "admin.html",
            admin_username=session.get("admin_username", "Admin"),
            total_courses=total_courses,
            total_eligibility=total_eligibility,
            total_faqs=total_faqs,
        )

    def _error_response(message, status_code):
        if request.path.startswith("/api/"):
            return jsonify({"error": message}), status_code
        return make_response(message, status_code)

    @app.errorhandler(400)
    def handle_bad_request(_exc):
        return _error_response("Bad request.", 400)

    @app.errorhandler(404)
    def handle_not_found(_exc):
        return _error_response("Resource not found.", 404)

    @app.errorhandler(405)
    def handle_method_not_allowed(_exc):
        return _error_response("Method not allowed.", 405)

    @app.errorhandler(413)
    def handle_payload_too_large(_exc):
        return _error_response("Request payload is too large.", 413)

    @app.errorhandler(500)
    def handle_internal_error(_exc):
        logger.error("Unhandled internal server error on path=%s", request.path)
        return _error_response("An internal server error occurred.", 500)

    @app.errorhandler(Exception)
    def handle_unexpected_exception(exc):
        logger.error(
            "Unexpected exception on path=%s type=%s",
            request.path,
            type(exc).__name__,
        )
        return _error_response("An unexpected error occurred.", 500)

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(debug=True, host="127.0.0.1", port=5000)

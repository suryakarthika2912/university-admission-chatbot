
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
from services.conversation_service import get_or_create_chat_session_token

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


def create_app():
    """
    Create and configure the Flask application.
    """

    templates_dir = os.path.join(base_dir, "templates")
    static_dir = os.path.join(base_dir, "static")

    app = Flask(
        __name__,
        template_folder=templates_dir,
        static_folder=static_dir
    )

    # Flask & session security configuration
    app.config["SECRET_KEY"] = os.getenv(
        "SECRET_KEY",
        "kgisl-admission-chatbot-dev-fallback-secret-key"
    )
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_SECURE"] = (
        os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
    )
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=2)

    # PostgreSQL configuration
    app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv("DATABASE_URL")
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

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
    def add_no_cache_headers(response):
        if request.path in ("/admin", "/login", "/logout"):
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
        return jsonify({"status": "healthy"})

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
        total_courses = Course.query.count()
        total_eligibility = Eligibility.query.count()
        total_faqs = FAQ.query.count()

        return render_template(
            "admin.html",
            admin_username=session.get("admin_username", "Admin"),
            total_courses=total_courses,
            total_eligibility=total_eligibility,
            total_faqs=total_faqs,
        )

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(debug=True, host="127.0.0.1", port=5000)

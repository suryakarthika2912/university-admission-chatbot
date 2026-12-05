import hmac
import logging
import os
import secrets
from functools import wraps

from flask import jsonify, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

logger = logging.getLogger(__name__)


def get_csrf_token():
    """
    Retrieve or generate a per-session CSRF token.
    """
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


def is_valid_csrf_token():
    """
    Validate the submitted CSRF token against the session token using constant-time comparison.
    """
    expected = session.get("csrf_token")
    if not expected:
        return False

    submitted = (
        request.headers.get("X-CSRF-Token")
        or request.form.get("csrf_token")
        or ((request.get_json(silent=True) or {}).get("csrf_token")
            if request.is_json else None)
    )

    if not submitted or not isinstance(submitted, str):
        return False

    return hmac.compare_digest(expected, submitted)


def csrf_protected(view_func):
    """
    Decorator enforcing CSRF token validation on state-changing requests.
    """
    @wraps(view_func)
    def wrapper(*args, **kwargs):
        if not is_valid_csrf_token():
            logger.warning("CSRF validation failed on path=%s", request.path)
            if request.path.startswith("/api/"):
                return jsonify({"error": "Invalid or missing CSRF token."}), 403
            return jsonify({"error": "Invalid or missing CSRF token."}), 403
        return view_func(*args, **kwargs)

    return wrapper


def is_admin_authenticated():
    """
    Return True if the current Flask session represents a logged-in admin.
    """
    return bool(
        session.get("admin_logged_in") is True
        and session.get("admin_username")
    )


def admin_required(view_func):
    """
    Protect HTML admin pages; redirect unauthenticated users to the login page.
    """
    @wraps(view_func)
    def wrapper(*args, **kwargs):
        if not is_admin_authenticated():
            return redirect(url_for("login", next=request.path))
        return view_func(*args, **kwargs)

    return wrapper


def admin_api_required(view_func):
    """
    Protect admin-only API endpoints; return 401 JSON for unauthenticated requests.
    """
    @wraps(view_func)
    def wrapper(*args, **kwargs):
        if not is_admin_authenticated():
            return jsonify({"error": "Administrator authentication required."}), 401
        return view_func(*args, **kwargs)

    return wrapper


def verify_admin_credentials(username, password):
    """
    Verify submitted username and password against environment-configured admin credentials.
    Returns (is_valid, error_message).
    """
    configured_username = os.getenv("ADMIN_USERNAME", "").strip()
    configured_hash = os.getenv("ADMIN_PASSWORD_HASH", "").strip()
    configured_plain = os.getenv("ADMIN_PASSWORD", "")

    if not configured_username or (not configured_hash and not configured_plain):
        logger.error("Admin login attempted while admin credentials are not configured.")
        return (
            False,
            "Admin authentication is not configured. Set ADMIN_USERNAME and "
            "ADMIN_PASSWORD_HASH in your environment variables."
        )

    if not username or not password:
        return False, "Username and password are required."

    # Support either pre-hashed ADMIN_PASSWORD_HASH (recommended) or runtime-hashed ADMIN_PASSWORD
    effective_hash = configured_hash or generate_password_hash(configured_plain)

    username_matches = hmac.compare_digest(username.strip(), configured_username)
    password_matches = check_password_hash(effective_hash, password)

    if not (username_matches and password_matches):
        logger.warning("Failed admin login attempt.")
        return False, "Invalid username or password."

    return True, None

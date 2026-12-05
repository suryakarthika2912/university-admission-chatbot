import logging
import os
import re
import sys
import unittest
from unittest.mock import MagicMock, patch

from sqlalchemy.exc import SQLAlchemyError
from werkzeug.security import generate_password_hash

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

os.environ["DATABASE_URL"] = "sqlite:///:memory:"

from app import create_app  # noqa: E402
from db import Course, Eligibility, FAQ, db  # noqa: E402
from rate_limiter import rate_limiter  # noqa: E402
from services import gemini_service  # noqa: E402


class Phase9Batch1TestCase(unittest.TestCase):
    def setUp(self):
        os.environ["DATABASE_URL"] = "sqlite:///:memory:"
        os.environ["APP_ENV"] = "development"
        os.environ.pop("SECRET_KEY", None)
        os.environ.pop("SESSION_COOKIE_SECURE", None)
        os.environ.pop("GEMINI_API_KEY", None)
        os.environ.pop("CHAT_RATE_LIMIT_PER_MINUTE", None)
        os.environ.pop("LOGIN_RATE_LIMIT_PER_MINUTE", None)
        os.environ["RATE_LIMIT_ENABLED"] = "true"
        rate_limiter.reset()
        gemini_service.reset_gemini_client()

        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

        with self.app.app_context():
            db.session.add(
                Course(
                    course_name="B.E. Computer Science and Engineering",
                    duration="4 years",
                    description="Core CSE",
                    program_level="UG",
                )
            )
            db.session.add(
                Eligibility(
                    program_level="UG",
                    admission_type="First Year",
                    community="BC",
                    criteria="45% MPC",
                    source_url="https://www.kgkite.ac.in/admission/",
                )
            )
            db.session.add(
                FAQ(
                    question="What is the fee structure?",
                    answer="2025-26 Mandatory Disclosure: First Year Rs. 1,51,000.",
                    category="Fees",
                )
            )
            db.session.commit()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()
        rate_limiter.reset()
        os.environ["APP_ENV"] = "development"
        os.environ.pop("SECRET_KEY", None)
        os.environ.pop("SESSION_COOKIE_SECURE", None)
        os.environ.pop("GEMINI_API_KEY", None)
        os.environ.pop("CHAT_RATE_LIMIT_PER_MINUTE", None)
        os.environ.pop("LOGIN_RATE_LIMIT_PER_MINUTE", None)
        gemini_service.reset_gemini_client()

    def test_security_headers_and_cache_control(self):
        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertEqual(home.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(home.headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(home.headers.get("Referrer-Policy"), "strict-origin-when-cross-origin")
        self.assertIn("camera=()", home.headers.get("Permissions-Policy", ""))
        self.assertIn("default-src 'self'", home.headers.get("Content-Security-Policy", ""))

        login_resp = self.client.get("/login")
        self.assertIn("no-store", login_resp.headers.get("Cache-Control", ""))

        hist_resp = self.client.get("/api/chat/history")
        self.assertIn("no-store", hist_resp.headers.get("Cache-Control", ""))

    def test_production_env_requires_strong_secret_and_sets_secure_cookies(self):
        os.environ["APP_ENV"] = "production"
        os.environ["DATABASE_URL"] = "sqlite:///:memory:"
        os.environ.pop("SECRET_KEY", None)

        with self.assertRaises(RuntimeError):
            create_app()

        os.environ["SECRET_KEY"] = "x" * 40
        prod_app = create_app()
        self.assertTrue(prod_app.config["SESSION_COOKIE_SECURE"])
        self.assertTrue(prod_app.config["SESSION_COOKIE_HTTPONLY"])
        self.assertEqual(prod_app.config["SESSION_COOKIE_SAMESITE"], "Lax")
        self.assertEqual(prod_app.config["MAX_CONTENT_LENGTH"], 1024 * 1024)

        resp = prod_app.test_client().get("/health")
        self.assertIn("max-age=31536000", resp.headers.get("Strict-Transport-Security", ""))

        with prod_app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()

    def test_input_validation_and_malformed_payloads(self):
        # Malformed JSON
        r_bad_json = self.client.post(
            "/api/chat", data="{not-valid-json", content_type="application/json"
        )
        self.assertEqual(r_bad_json.status_code, 400)
        self.assertIn("error", r_bad_json.get_json())

        # Non-dict JSON array
        r_list = self.client.post("/api/chat", json=["hello"])
        self.assertEqual(r_list.status_code, 400)

        # Non-string message
        r_int = self.client.post("/api/chat", json={"message": 12345})
        self.assertEqual(r_int.status_code, 400)

        # Over-length message (> 1000 chars)
        r_long = self.client.post("/api/chat", json={"message": "a" * 1001})
        self.assertEqual(r_long.status_code, 400)
        self.assertIn("1000", r_long.get_json()["error"])

        # Over-length FAQ category query parameter
        r_cat = self.client.get("/api/faqs?category=" + ("c" * 101))
        self.assertEqual(r_cat.status_code, 400)

        # 404 JSON on unknown API path
        r_404 = self.client.get("/api/does-not-exist")
        self.assertEqual(r_404.status_code, 404)
        self.assertEqual(r_404.get_json(), {"error": "Resource not found."})

    def test_chat_and_login_rate_limiting(self):
        os.environ["CHAT_RATE_LIMIT_PER_MINUTE"] = "2"
        self.assertEqual(self.client.post("/api/chat", json={"message": "hi"}).status_code, 200)
        self.assertEqual(self.client.post("/api/chat", json={"message": "hello"}).status_code, 200)

        limited = self.client.post("/api/chat", json={"message": "UG courses"})
        self.assertEqual(limited.status_code, 429)
        self.assertIn("Retry-After", limited.headers)
        self.assertIn("Too many requests", limited.get_json()["error"])

        # Login rate limit
        rate_limiter.reset()
        os.environ["LOGIN_RATE_LIMIT_PER_MINUTE"] = "2"
        os.environ["ADMIN_USERNAME"] = "adminuser"
        os.environ["ADMIN_PASSWORD_HASH"] = generate_password_hash("AdminPass!123")

        login_html = self.client.get("/login").get_data(as_text=True)
        token = re.search(r'name="csrf_token" value="([^"]+)"', login_html).group(1)

        self.assertEqual(
            self.client.post("/login", data={"csrf_token": token, "username": "adminuser", "password": "bad"}).status_code,
            401,
        )
        self.assertEqual(
            self.client.post("/login", data={"csrf_token": token, "username": "adminuser", "password": "bad"}).status_code,
            401,
        )
        login_limited = self.client.post(
            "/login", data={"csrf_token": token, "username": "adminuser", "password": "bad"}
        )
        self.assertEqual(login_limited.status_code, 429)
        self.assertIn("Retry-After", login_limited.headers)

    def test_health_endpoint_and_safe_db_error_responses(self):
        ok_health = self.client.get("/health")
        self.assertEqual(ok_health.status_code, 200)
        self.assertEqual(ok_health.get_json(), {"status": "healthy", "database": "connected"})

        with patch("app.db.session.execute", side_effect=SQLAlchemyError("secret-db-uri")):
            bad_health = self.client.get("/health")
            self.assertEqual(bad_health.status_code, 503)
            self.assertEqual(
                bad_health.get_json(),
                {"status": "unhealthy", "database": "unavailable"},
            )
            self.assertNotIn("secret-db-uri", bad_health.get_data(as_text=True))

        with patch("api.index.Course") as mock_course_cls:
            mock_course_cls.query.order_by.side_effect = SQLAlchemyError("secret-pg-password")
            res = self.client.get("/api/courses")
            self.assertEqual(res.status_code, 500)
            self.assertNotIn("secret-pg-password", res.get_data(as_text=True))

    def test_gemini_timeout_and_safe_logging_no_secret_leak(self):
        os.environ["GEMINI_API_KEY"] = "super-secret-gemini-key-xyz"
        os.environ["GEMINI_TIMEOUT_SECONDS"] = "7"
        gemini_service.reset_gemini_client()

        with self.assertLogs("services.gemini_service", level=logging.WARNING) as cm:
            with patch("services.gemini_service.genai.Client") as mock_client_cls:
                mock_client = MagicMock()
                mock_client.models.generate_content.side_effect = gemini_service.genai_errors.APIError(
                    503, {"error": {"message": "overloaded"}}, None
                )
                mock_client_cls.return_value = mock_client

                res = self.client.post("/api/chat", json={"message": "What is the fee structure?"})
                self.assertEqual(res.status_code, 200)
                self.assertIn("1,51,000", res.get_json()["bot_response"])

                config_passed = mock_client.models.generate_content.call_args.kwargs["config"]
                self.assertEqual(config_passed.http_options.timeout, 7000)

        joined_logs = "\n".join(cm.output)
        self.assertIn("status=503", joined_logs)
        self.assertNotIn("super-secret-gemini-key-xyz", joined_logs)


if __name__ == "__main__":
    unittest.main()

import logging
import os
import re
import sys
import unittest
from unittest.mock import MagicMock, PropertyMock, patch

from sqlalchemy.exc import SQLAlchemyError
from werkzeug.security import generate_password_hash

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

os.environ["DATABASE_URL"] = "sqlite:///:memory:"

from app import create_app, normalize_database_uri  # noqa: E402
from db import ChatMessage, Conversation, Course, Eligibility, FAQ, db  # noqa: E402
from rate_limiter import rate_limiter  # noqa: E402
from seed_data import seed_database_if_empty  # noqa: E402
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

    def test_database_uri_normalization_and_idempotent_seed(self):
        self.assertEqual(
            normalize_database_uri("postgres://user:pass@host:5432/db"),
            "postgresql+psycopg://user:pass@host:5432/db",
        )
        self.assertEqual(
            normalize_database_uri("postgresql://user:pass@host:5432/db"),
            "postgresql+psycopg://user:pass@host:5432/db",
        )
        self.assertEqual(
            normalize_database_uri("postgresql+psycopg://user:pass@host:5432/db"),
            "postgresql+psycopg://user:pass@host:5432/db",
        )

        # Clear tables in isolated SQLite test DB and verify idempotent seeding
        with self.app.app_context():
            FAQ.query.delete()
            Eligibility.query.delete()
            Course.query.delete()
            db.session.commit()

            first_seed = seed_database_if_empty()
            self.assertEqual(first_seed, {"courses": 16, "eligibility": 8, "faqs": 12})
            self.assertEqual(Course.query.count(), 16)
            self.assertEqual(Eligibility.query.count(), 8)
            self.assertEqual(FAQ.query.count(), 12)

            # Second run must not duplicate records
            second_seed = seed_database_if_empty()
            self.assertEqual(second_seed, {"courses": 0, "eligibility": 0, "faqs": 0})
            self.assertEqual(Course.query.count(), 16)

    def test_wsgi_bootstrap_initializes_fresh_database(self):
        import tempfile
        from sqlalchemy import text

        os.environ["SKIP_DB_BOOTSTRAP"] = "1"
        import wsgi

        with tempfile.TemporaryDirectory() as tmpdir:
            db_file = os.path.join(tmpdir, "fresh_test.db")
            fresh_uri = f"sqlite:///{db_file}"
            os.environ["DATABASE_URL"] = fresh_uri
            os.environ["AUTO_CREATE_TABLES"] = "false"
            os.environ["SKIP_DB_BOOTSTRAP"] = "0"

            try:
                fresh_app = create_app()
                with patch.object(db, "create_all") as mock_create_all:
                    wsgi.bootstrap_production_database(fresh_app)
                mock_create_all.assert_not_called()

                with fresh_app.app_context():
                    version_row = db.session.execute(
                        text("SELECT version_num FROM alembic_version")
                    ).scalar_one()
                    self.assertEqual(version_row, "2b4f8c9a1d02")
                    self.assertEqual(Course.query.count(), 16)
                    self.assertEqual(Eligibility.query.count(), 8)
                    self.assertEqual(FAQ.query.count(), 12)
                    self.assertEqual(Conversation.query.count(), 0)
                    self.assertEqual(ChatMessage.query.count(), 0)
                    db.session.remove()
                    db.engine.dispose()
            finally:
                os.environ.pop("SKIP_DB_BOOTSTRAP", None)
                os.environ["AUTO_CREATE_TABLES"] = "true"
                os.environ["DATABASE_URL"] = "sqlite:///:memory:"

    def test_wsgi_bootstrap_fails_startup_on_migration_error_and_unlocks_advisory_lock(self):
        os.environ["SKIP_DB_BOOTSTRAP"] = "1"
        import wsgi

        os.environ["SKIP_DB_BOOTSTRAP"] = "0"
        try:
            # 1. Verify failure propagates cleanly, logs error, and skips create_all / seeding
            with self.assertLogs("wsgi", level=logging.ERROR) as cm:
                with (
                    patch.object(wsgi, "alembic_upgrade", side_effect=SQLAlchemyError("migration-boom")),
                    patch.object(db, "create_all") as mock_create_all,
                    patch.object(wsgi, "seed_database_if_empty") as mock_seed,
                ):
                    with self.assertRaises(SQLAlchemyError):
                        wsgi.bootstrap_production_database(self.app)
                    mock_create_all.assert_not_called()
                    mock_seed.assert_not_called()

            self.assertIn("Failing startup", "\n".join(cm.output))

            # 2. Verify PostgreSQL advisory lock & unlock both run even when migration raises
            mock_lock_conn = MagicMock()
            mock_engine = MagicMock()
            mock_engine.dialect.name = "postgresql"
            mock_engine.connect.return_value.execution_options.return_value.__enter__.return_value = (
                mock_lock_conn
            )

            with self.app.app_context():
                with self.assertLogs("wsgi", level=logging.ERROR):
                    with (
                        patch.object(
                            type(wsgi.db),
                            "engine",
                            new_callable=PropertyMock,
                            return_value=mock_engine,
                        ),
                        patch.object(wsgi, "alembic_upgrade", side_effect=RuntimeError("pg-migrate-fail")),
                        patch.object(wsgi, "seed_database_if_empty") as mock_seed,
                    ):
                        with self.assertRaises(RuntimeError):
                            wsgi.bootstrap_production_database(self.app)
                        mock_seed.assert_not_called()

            executed_sql = [str(call.args[0]) for call in mock_lock_conn.execute.call_args_list]
            self.assertTrue(any("pg_advisory_lock" in sql for sql in executed_sql))
            self.assertTrue(any("pg_advisory_unlock" in sql for sql in executed_sql))

            # 3. Verify Procfile does not enable --preload
            with open(os.path.join(PROJECT_ROOT, "Procfile"), encoding="utf-8") as procfile:
                self.assertNotIn("--preload", procfile.read())
        finally:
            os.environ.pop("SKIP_DB_BOOTSTRAP", None)


if __name__ == "__main__":
    unittest.main()

import os
import re
import sys
import unittest
from unittest.mock import MagicMock, patch

from werkzeug.security import generate_password_hash

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

os.environ["DATABASE_URL"] = "sqlite:///:memory:"

from app import create_app  # noqa: E402
from db import ChatMessage, Conversation, Course, Eligibility, FAQ, db  # noqa: E402
from rate_limiter import rate_limiter  # noqa: E402
from services import gemini_service  # noqa: E402
from services.conversation_service import MAX_CONTEXT_MESSAGES  # noqa: E402


class Phase8Batch1TestCase(unittest.TestCase):
    def setUp(self):
        os.environ["DATABASE_URL"] = "sqlite:///:memory:"
        os.environ.pop("GEMINI_API_KEY", None)
        os.environ.pop("GEMINI_MODEL", None)
        rate_limiter.reset()
        gemini_service.reset_gemini_client()

        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

        with self.app.app_context():
            db.session.add_all([
                Course(
                    course_name="B.E. Computer Science and Engineering",
                    duration="4 years",
                    description="Core computer science, algorithms, and software systems.",
                    program_level="UG",
                ),
                Course(
                    course_name="B.E. Electronics and Communication Engineering",
                    duration="4 years",
                    description="Embedded systems, VLSI, communication networks, and signal processing.",
                    program_level="UG",
                ),
                Course(
                    course_name="B.Tech. Artificial Intelligence and Data Science",
                    duration="4 years",
                    description="Machine learning, data engineering, and analytics.",
                    program_level="UG",
                ),
                Course(
                    course_name="M.E. Computer Science and Engineering",
                    duration="2 years",
                    description="Postgraduate CSE research and systems.",
                    program_level="PG",
                ),
                Eligibility(
                    program_level="UG",
                    admission_type="First Year",
                    community="BC",
                    criteria="Pass in 12th standard with at least 45% aggregate marks in MPC.",
                    source_url="https://www.kgkite.ac.in/admission/",
                ),
                Eligibility(
                    program_level="UG",
                    admission_type="First Year",
                    community="MBC",
                    criteria="Pass in 12th standard with at least 40% aggregate marks in MPC.",
                    source_url="https://www.kgkite.ac.in/admission/",
                ),
                FAQ(
                    question="What is the fee structure at KGiSL Institute of Technology?",
                    answer=(
                        "Published 2025-26 Mandatory Disclosure: First Year Total Rs. 1,51,000; "
                        "Second Year Onwards Total Rs. 96,000 (not confirmed 2026-27 fees).\n"
                        "Source: https://www.kgkite.ac.in/wp-content/uploads/2026/02/Mandatory-Disclosure-2025-26-1.pdf"
                    ),
                    category="Fees",
                ),
            ])
            db.session.commit()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()
        os.environ.pop("GEMINI_API_KEY", None)
        os.environ.pop("GEMINI_MODEL", None)
        gemini_service.reset_gemini_client()

    def test_conversation_persistence_and_page_refresh_continuity(self):
        home_html = self.client.get("/").get_data(as_text=True)
        self.assertIn('id="reset-chat-btn"', home_html)
        self.assertIn('name="csrf-token"', home_html)

        res1 = self.client.post("/api/chat", json={"message": "What UG courses are available?"})
        self.assertEqual(res1.status_code, 200)
        body1 = res1.get_json()
        self.assertEqual(body1["user_message"], "What UG courses are available?")
        self.assertIn("B.E. Electronics and Communication Engineering", body1["bot_response"])

        # Simulate page refresh: GET /api/chat/history returns persisted messages
        hist_res = self.client.get("/api/chat/history")
        self.assertEqual(hist_res.status_code, 200)
        hist_json = hist_res.get_json()
        self.assertNotIn("session_token", hist_json)
        self.assertNotIn("session_token_hash", hist_json)
        self.assertEqual(len(hist_json["messages"]), 2)
        self.assertEqual(hist_json["messages"][0]["role"], "user")
        self.assertEqual(hist_json["messages"][1]["role"], "assistant")

        with self.app.app_context():
            self.assertEqual(Conversation.query.count(), 1)
            self.assertEqual(ChatMessage.query.count(), 2)

    def test_multi_turn_ordinal_and_pronoun_followups_fallback_mode(self):
        # Turn 1: list UG courses
        r1 = self.client.post("/api/chat", json={"message": "What UG courses are available?"})
        self.assertEqual(r1.status_code, 200)
        self.assertIn("1. B.E. Computer Science and Engineering", r1.get_json()["bot_response"])
        self.assertIn("2. B.E. Electronics and Communication Engineering", r1.get_json()["bot_response"])

        # Turn 2: ordinal reference "the second one"
        r2 = self.client.post("/api/chat", json={"message": "Tell me more about the second one."})
        self.assertEqual(r2.status_code, 200)
        reply2 = r2.get_json()["bot_response"]
        self.assertIn("B.E. Electronics and Communication Engineering", reply2)
        self.assertIn("VLSI", reply2)
        self.assertNotIn("B.Tech. Artificial Intelligence and Data Science", reply2)

        # Turn 3: pronoun reference "What about its eligibility?"
        r3 = self.client.post("/api/chat", json={"message": "What about its eligibility?"})
        self.assertEqual(r3.status_code, 200)
        reply3 = r3.get_json()["bot_response"]
        self.assertIn("45%", reply3)
        self.assertIn("https://www.kgkite.ac.in/admission/", reply3)

        # Turn 4: pronoun + fee "What is its fee?" preserves 2025-26 historical label
        r4 = self.client.post("/api/chat", json={"message": "What is its fee?"})
        self.assertEqual(r4.status_code, 200)
        reply4 = r4.get_json()["bot_response"]
        self.assertIn("2025-26", reply4)
        self.assertIn("1,51,000", reply4)
        self.assertIn("not confirmed 2026-27", reply4.lower())

        # Turn 5: eligibility category follow-up ("What is the UG eligibility for BC?" -> "What about MBC?")
        r5 = self.client.post("/api/chat", json={"message": "What is the UG eligibility for BC?"})
        self.assertIn("45%", r5.get_json()["bot_response"])
        r6 = self.client.post("/api/chat", json={"message": "What about MBC?"})
        self.assertEqual(r6.status_code, 200)
        self.assertIn("40%", r6.get_json()["bot_response"])

    def test_multi_turn_context_passed_to_mocked_gemini_and_503_fallback(self):
        os.environ["GEMINI_API_KEY"] = "test-key-never-leaked"
        gemini_service.reset_gemini_client()

        with patch("services.gemini_service.genai.Client") as mock_client_cls:
            mock_client = MagicMock()
            mock_client.models.generate_content.side_effect = [
                MagicMock(
                    text=(
                        "Here are our UG courses:\n"
                        "1. B.E. Computer Science and Engineering\n"
                        "2. B.E. Electronics and Communication Engineering"
                    )
                ),
                MagicMock(
                    text=(
                        "B.E. Electronics and Communication Engineering is a 4-year UG programme "
                        "covering Embedded systems and VLSI."
                    )
                ),
                gemini_service.genai_errors.APIError(
                    503, {"error": {"message": "High demand"}}, None
                ),
            ]
            mock_client_cls.return_value = mock_client

            r1 = self.client.post("/api/chat", json={"message": "What UG courses are available?"})
            self.assertEqual(r1.status_code, 200)

            r2 = self.client.post("/api/chat", json={"message": "Tell me more about the second one."})
            self.assertEqual(r2.status_code, 200)
            self.assertIn("VLSI", r2.get_json()["bot_response"])

            # Verify Gemini received conversation history + resolved course in prompt
            prompt_sent = mock_client.models.generate_content.call_args_list[1].kwargs["contents"]
            self.assertIn("[Recent Conversation History]", prompt_sent)
            self.assertIn("[Resolved Follow-up Reference]", prompt_sent)
            self.assertIn("B.E. Electronics and Communication Engineering", prompt_sent)

            # Turn 3 triggers HTTP 503 -> falls back cleanly using context
            r3 = self.client.post("/api/chat", json={"message": "What is its fee?"})
            self.assertEqual(r3.status_code, 200)
            self.assertIn("2025-26", r3.get_json()["bot_response"])
            self.assertNotIn("test-key-never-leaked", r3.get_json()["bot_response"])

    def test_session_isolation_between_different_browsers(self):
        client_a = self.app.test_client()
        client_b = self.app.test_client()

        # Session A asks for UG courses
        res_a = client_a.post("/api/chat", json={"message": "What UG courses are available?"})
        self.assertEqual(res_a.status_code, 200)
        self.assertEqual(len(client_a.get("/api/chat/history").get_json()["messages"]), 2)

        # Session B has empty history and cannot resolve Session A's "the second one"
        hist_b = client_b.get("/api/chat/history").get_json()
        self.assertEqual(hist_b["messages"], [])

        res_b = client_b.post("/api/chat", json={"message": "Tell me more about the second one."})
        self.assertEqual(res_b.status_code, 200)
        self.assertNotIn("VLSI", res_b.get_json()["bot_response"])

        # Resetting Session B does not affect Session A's history
        csrf_b = hist_b["csrf_token"]
        reset_b = client_b.post("/api/chat/reset", headers={"X-CSRF-Token": csrf_b})
        self.assertEqual(reset_b.status_code, 200)
        self.assertEqual(len(client_a.get("/api/chat/history").get_json()["messages"]), 2)

    def test_conversation_reset_clears_active_context_and_requires_csrf(self):
        self.client.post("/api/chat", json={"message": "What UG courses are available?"})
        hist = self.client.get("/api/chat/history").get_json()
        self.assertEqual(len(hist["messages"]), 2)
        csrf_token = hist["csrf_token"]

        # Reset without CSRF token must fail
        bad_reset = self.client.post("/api/chat/reset")
        self.assertEqual(bad_reset.status_code, 403)

        # Reset with valid CSRF token succeeds and clears active history
        ok_reset = self.client.post("/api/chat/reset", headers={"X-CSRF-Token": csrf_token})
        self.assertEqual(ok_reset.status_code, 200)
        self.assertEqual(self.client.get("/api/chat/history").get_json()["messages"], [])

        # Prior conversation context must NOT be used after reset
        after_reset = self.client.post("/api/chat", json={"message": "Tell me more about the second one."})
        self.assertEqual(after_reset.status_code, 200)
        self.assertNotIn("VLSI", after_reset.get_json()["bot_response"])

    def test_bounded_history_limit(self):
        os.environ["GEMINI_API_KEY"] = "test-key-never-leaked"
        gemini_service.reset_gemini_client()

        # Send 6 turns (12 messages) before checking prompt history length on turn 7
        for i in range(1, 7):
            self.client.post("/api/chat", json={"message": f"hi {i}" if i == 1 else "hello"})

        with patch("services.gemini_service.genai.Client") as mock_client_cls:
            mock_client = MagicMock()
            mock_client.models.generate_content.return_value = MagicMock(text="Bounded reply.")
            mock_client_cls.return_value = mock_client

            self.client.post("/api/chat", json={"message": "What is the fee structure?"})
            prompt_sent = mock_client.models.generate_content.call_args.kwargs["contents"]

            history_block = prompt_sent.split("[Recent Conversation History]\n", 1)[1].split("\n\nRetrieved Database Context:", 1)[0]
            history_lines = [line for line in history_block.splitlines() if line.startswith(("Student:", "Assistant:"))]
            self.assertEqual(len(history_lines), MAX_CONTEXT_MESSAGES)

    def test_public_endpoints_and_admin_auth_remain_functional(self):
        health_json = self.client.get("/health").get_json()
        self.assertEqual(health_json["status"], "healthy")
        self.assertEqual(health_json["database"], "connected")
        self.assertEqual(len(self.client.get("/api/courses").get_json()), 4)
        self.assertEqual(len(self.client.get("/api/eligibility").get_json()), 2)
        self.assertEqual(len(self.client.get("/api/faqs").get_json()), 1)
        self.assertEqual(self.client.get("/admin").status_code, 302)
        self.assertEqual(self.client.get("/api/admin/stats").status_code, 401)

        os.environ["ADMIN_USERNAME"] = "adminuser"
        os.environ["ADMIN_PASSWORD_HASH"] = generate_password_hash("AdminPass!123")
        login_html = self.client.get("/login").get_data(as_text=True)
        token = re.search(r'name="csrf_token" value="([^"]+)"', login_html).group(1)
        login_res = self.client.post(
            "/login",
            data={"csrf_token": token, "username": "adminuser", "password": "AdminPass!123"},
        )
        self.assertEqual(login_res.status_code, 302)
        self.assertEqual(self.client.get("/api/admin/stats").status_code, 200)


if __name__ == "__main__":
    unittest.main()

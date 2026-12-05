import os
import re
import sys
import unittest
from unittest.mock import MagicMock, patch

import httpx2
import requests
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.security import generate_password_hash

# Ensure src/ is on sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

# Configure in-memory SQLite before importing/creating the app
os.environ["DATABASE_URL"] = "sqlite:///:memory:"

from app import create_app  # noqa: E402
from db import Course, Eligibility, FAQ, db  # noqa: E402
from rate_limiter import rate_limiter  # noqa: E402
from services import gemini_service  # noqa: E402
from services.prompt_builder import build_grounded_prompt, build_system_instruction  # noqa: E402
from services.retrieval_service import retrieve_admission_context  # noqa: E402


class Phase7Batch2TestCase(unittest.TestCase):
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
                    description="Core computer science and software engineering",
                    program_level="UG",
                ),
                Course(
                    course_name="B.E. CSE (Cybersecurity)",
                    duration="4 years",
                    description="Specialized cybersecurity programme",
                    program_level="UG",
                ),
                Course(
                    course_name="B.E. CSE (Artificial Intelligence and Machine Learning)",
                    duration="4 years",
                    description="UG CSE specialization in AI and Machine Learning",
                    program_level="UG",
                ),
                Course(
                    course_name="B.Tech. Artificial Intelligence and Data Science",
                    duration="4 years",
                    description="UG programme in AI and Data Science",
                    program_level="UG",
                ),
                Course(
                    course_name="M.E. Computer Science and Engineering",
                    duration="2 years",
                    description="Postgraduate CSE programme",
                    program_level="PG",
                ),
                Course(
                    course_name="Ph.D. Computer Science and Engineering",
                    duration="Minimum 3 years full-time / 4 years part-time",
                    description="Doctoral research in CSE",
                    program_level="Ph.D.",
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
                    admission_type="Lateral Entry",
                    community="Other Communities",
                    criteria="55% in 3-year Diploma or B.Sc. with Mathematics.",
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
                FAQ(
                    question="What is the K-SAT scholarship examination?",
                    answer=(
                        "K-SAT-2026 (2026 admission) offers up to 80% scholarship. "
                        "Portal shows Registration Closed.\n"
                        "Source: https://www.kgkite.ac.in/scholarship/"
                    ),
                    category="Scholarships",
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

    # ------------------------------------------------------------------
    # Task 1: Retrieval Service Tests
    # ------------------------------------------------------------------
    def test_retrieve_matching_courses_by_name_and_level(self):
        with self.app.app_context():
            ctx_cyber = retrieve_admission_context("Tell me about Cybersecurity")
            self.assertTrue(ctx_cyber["has_results"])
            self.assertEqual(len(ctx_cyber["courses"]), 1)
            self.assertIn("Cybersecurity", ctx_cyber["courses"][0]["course_name"])
            self.assertEqual(ctx_cyber["eligibility"], [])

            ctx_aiml = retrieve_admission_context("Tell me about Artificial Intelligence and Machine Learning")
            self.assertEqual(len(ctx_aiml["courses"]), 1)
            self.assertEqual(
                ctx_aiml["courses"][0]["course_name"],
                "B.E. CSE (Artificial Intelligence and Machine Learning)",
            )

            ctx_aiml_abbr = retrieve_admission_context("Tell me about AIML courses")
            self.assertEqual(len(ctx_aiml_abbr["courses"]), 1)
            self.assertEqual(
                ctx_aiml_abbr["courses"][0]["course_name"],
                "B.E. CSE (Artificial Intelligence and Machine Learning)",
            )

            ctx_ug = retrieve_admission_context("What are the UG courses?")
            self.assertEqual(len(ctx_ug["courses"]), 4)
            self.assertTrue(all(c["program_level"] == "UG" for c in ctx_ug["courses"]))

            ctx_pg = retrieve_admission_context("What are the PG courses?")
            self.assertEqual(len(ctx_pg["courses"]), 1)
            self.assertEqual(ctx_pg["courses"][0]["program_level"], "PG")

            ctx_phd = retrieve_admission_context("Show Ph.D. programmes")
            self.assertEqual(len(ctx_phd["courses"]), 1)
            self.assertEqual(ctx_phd["courses"][0]["program_level"], "Ph.D.")

    def test_retrieve_eligibility_filters(self):
        with self.app.app_context():
            ctx = retrieve_admission_context("What is the first year UG eligibility for BC?")
            self.assertTrue(ctx["has_results"])
            self.assertEqual(len(ctx["eligibility"]), 1)
            self.assertEqual(ctx["eligibility"][0]["community"], "BC")
            self.assertEqual(ctx["eligibility"][0]["admission_type"], "First Year")
            self.assertIn("https://www.kgkite.ac.in/admission/", ctx["source_urls"])

            ctx_lat = retrieve_admission_context("Lateral entry eligibility for OC")
            self.assertEqual(len(ctx_lat["eligibility"]), 1)
            self.assertEqual(ctx_lat["eligibility"][0]["admission_type"], "Lateral Entry")
            self.assertEqual(ctx_lat["eligibility"][0]["community"], "Other Communities")

    def test_retrieve_relevant_faqs_and_urls(self):
        with self.app.app_context():
            ctx = retrieve_admission_context("What is the tuition fee structure?")
            self.assertTrue(ctx["has_results"])
            self.assertGreaterEqual(len(ctx["faqs"]), 1)
            self.assertEqual(ctx["faqs"][0]["category"], "Fees")
            self.assertEqual(ctx["courses"], [])
            self.assertIn(
                "https://www.kgkite.ac.in/wp-content/uploads/2026/02/Mandatory-Disclosure-2025-26-1.pdf",
                ctx["source_urls"],
            )

            # B.Tech fee question must prioritize fee FAQ and NOT return all courses
            ctx_btech_fee = retrieve_admission_context(
                "What is the fee structure for B.Tech courses at KGiSL?"
            )
            self.assertTrue(ctx_btech_fee["intent"]["is_fee_question"])
            self.assertEqual(ctx_btech_fee["courses"], [])
            self.assertGreaterEqual(len(ctx_btech_fee["faqs"]), 1)
            self.assertEqual(ctx_btech_fee["faqs"][0]["category"], "Fees")
            self.assertIn("2025-26", ctx_btech_fee["faqs"][0]["answer"])

    def test_empty_retrieval_and_db_error_handling(self):
        with self.app.app_context():
            ctx = retrieve_admission_context("What is the cafeteria menu on Mars?")
            self.assertFalse(ctx["has_results"])
            self.assertFalse(ctx["db_error"])
            self.assertEqual(ctx["courses"], [])
            self.assertEqual(ctx["eligibility"], [])
            self.assertEqual(ctx["faqs"], [])

        with self.app.app_context():
            with patch("services.retrieval_service._retrieve_courses", side_effect=SQLAlchemyError("db fail")):
                ctx_err = retrieve_admission_context("UG courses")
                self.assertTrue(ctx_err["db_error"])
                self.assertFalse(ctx_err["has_results"])

    # ------------------------------------------------------------------
    # Task 2: Prompt Builder & Grounding Tests
    # ------------------------------------------------------------------
    def test_prompt_construction_and_grounding_rules(self):
        system_inst = build_system_instruction()
        self.assertIn("ONLY using the database context", system_inst)
        self.assertIn("2025-26", system_inst)
        self.assertIn("2026-27", system_inst)
        self.assertIn("K-SAT", system_inst)
        self.assertIn("https://www.kgkite.ac.in/admission/", system_inst)
        self.assertIn("missing database record as proof", system_inst)

        with self.app.app_context():
            ctx = retrieve_admission_context("What is the fee structure?")
            prompt = build_grounded_prompt("What is the fee structure?", ctx)
            self.assertIn("Student Question:\nWhat is the fee structure?", prompt)
            self.assertIn("[FAQs]", prompt)
            self.assertIn("Rs. 1,51,000", prompt)
            self.assertIn("[Official Source URLs]", prompt)
            self.assertIn("Mandatory-Disclosure-2025-26-1.pdf", prompt)

            empty_ctx = retrieve_admission_context("Unknown question on Pluto")
            empty_prompt = build_grounded_prompt("Unknown question on Pluto", empty_ctx)
            self.assertIn("No matching records found", empty_prompt)
            self.assertIn("https://www.kgkite.ac.in/admission/", empty_prompt)

    # ------------------------------------------------------------------
    # Task 3: Chat Integration, Mocked Gemini & Fallbacks
    # ------------------------------------------------------------------
    def test_chat_uses_mocked_gemini_with_grounded_context(self):
        os.environ["GEMINI_API_KEY"] = "test-key-never-exposed"
        gemini_service.reset_gemini_client()

        with patch("services.gemini_service.genai.Client") as mock_client_cls:
            mock_client = MagicMock()
            mock_client.models.generate_content.return_value = MagicMock(
                text="Based on our 2025-26 Mandatory Disclosure, First Year total is Rs. 1,51,000. Source: https://www.kgkite.ac.in/wp-content/uploads/2026/02/Mandatory-Disclosure-2025-26-1.pdf"
            )
            mock_client_cls.return_value = mock_client

            res = self.client.post("/api/chat", json={"message": "What is the fee structure?"})
            self.assertEqual(res.status_code, 200)
            payload = res.get_json()
            self.assertEqual(payload["user_message"], "What is the fee structure?")
            self.assertIn("1,51,000", payload["bot_response"])
            self.assertNotIn("test-key-never-exposed", payload["bot_response"])

            call_kwargs = mock_client.models.generate_content.call_args.kwargs
            self.assertEqual(call_kwargs["model"], "gemini-3.8-flash")
            self.assertIn("Rs. 1,51,000", call_kwargs["contents"])

    def test_chat_fallback_on_http_503(self):
        os.environ["GEMINI_API_KEY"] = "test-key-never-exposed"
        gemini_service.reset_gemini_client()

        with patch("services.gemini_service.genai.Client") as mock_client_cls:
            mock_client = MagicMock()
            mock_client.models.generate_content.side_effect = gemini_service.genai_errors.APIError(
                503, {"error": {"message": "Service unavailable"}}, None
            )
            mock_client_cls.return_value = mock_client

            res = self.client.post("/api/chat", json={"message": "What are the UG courses?"})
            self.assertEqual(res.status_code, 200)
            body = res.get_json()
            self.assertIn("B.E. Computer Science and Engineering", body["bot_response"])
            self.assertNotIn("503", body["bot_response"])
            self.assertNotIn("test-key-never-exposed", body["bot_response"])

    def test_chat_fallback_on_missing_api_key(self):
        os.environ.pop("GEMINI_API_KEY", None)
        gemini_service.reset_gemini_client()

        res_courses = self.client.post("/api/chat", json={"message": "What are the PG courses?"})
        self.assertEqual(res_courses.status_code, 200)
        self.assertIn("M.E. Computer Science and Engineering", res_courses.get_json()["bot_response"])

        res_elig = self.client.post("/api/chat", json={"message": "What is the UG eligibility for BC?"})
        self.assertEqual(res_elig.status_code, 200)
        self.assertIn("45%", res_elig.get_json()["bot_response"])

        res_faq = self.client.post("/api/chat", json={"message": "Tell me about K-SAT"})
        self.assertEqual(res_faq.status_code, 200)
        self.assertIn("K-SAT-2026", res_faq.get_json()["bot_response"])

        res_unknown = self.client.post("/api/chat", json={"message": "Is there a swimming pool on Mars?"})
        self.assertEqual(res_unknown.status_code, 200)
        self.assertIn("rephrase", res_unknown.get_json()["bot_response"].lower())

    def test_chat_fallback_on_network_errors(self):
        os.environ["GEMINI_API_KEY"] = "test-key-never-exposed"
        gemini_service.reset_gemini_client()

        for err in (
            httpx2.ConnectError("connection failed"),
            requests.exceptions.ConnectionError("requests failed"),
        ):
            with patch("services.gemini_service.genai.Client") as mock_client_cls:
                mock_client = MagicMock()
                mock_client.models.generate_content.side_effect = err
                mock_client_cls.return_value = mock_client

                res = self.client.post("/api/chat", json={"message": "What is the fee structure?"})
                self.assertEqual(res.status_code, 200)
                self.assertIn("1,51,000", res.get_json()["bot_response"])
                self.assertNotIn("connection failed", res.get_json()["bot_response"])

    def test_btech_fee_and_aiml_chat_responses_with_fallback(self):
        os.environ.pop("GEMINI_API_KEY", None)
        gemini_service.reset_gemini_client()

        res_btech_fee = self.client.post(
            "/api/chat",
            json={"message": "What is the fee structure for B.Tech courses at KGiSL?"},
        )
        self.assertEqual(res_btech_fee.status_code, 200)
        fee_reply = res_btech_fee.get_json()["bot_response"]
        self.assertIn("2025-26", fee_reply)
        self.assertIn("1,51,000", fee_reply)
        self.assertNotIn("B.E. Mechanical Engineering", fee_reply)
        self.assertIn("not confirmed 2026-27", fee_reply.lower())

        res_general_fee = self.client.post(
            "/api/chat",
            json={"message": "What is the fee structure?"},
        )
        self.assertEqual(res_general_fee.status_code, 200)
        self.assertIn("2025-26", res_general_fee.get_json()["bot_response"])

        res_aiml = self.client.post(
            "/api/chat",
            json={"message": "Tell me about Artificial Intelligence and Machine Learning"},
        )
        self.assertEqual(res_aiml.status_code, 200)
        aiml_reply = res_aiml.get_json()["bot_response"]
        self.assertIn("B.E. CSE (Artificial Intelligence and Machine Learning)", aiml_reply)
        self.assertNotIn("B.Tech. Artificial Intelligence and Data Science", aiml_reply)

        res_ug = self.client.post(
            "/api/chat",
            json={"message": "What are the UG courses?"},
        )
        self.assertEqual(res_ug.status_code, 200)
        ug_reply = res_ug.get_json()["bot_response"]
        self.assertIn("B.E. Computer Science and Engineering", ug_reply)
        self.assertIn("B.Tech. Artificial Intelligence and Data Science", ug_reply)

    def test_frontend_script_safe_markdown_and_no_innerhtml(self):
        import json
        import subprocess

        script_path = os.path.join(SRC_DIR, "static", "script.js")
        with open(script_path, "r", encoding="utf-8") as f:
            script_src = f.read()

        self.assertNotIn(".innerHTML", script_src)
        self.assertNotIn("innerHTML =", script_src)
        self.assertIn("createSafeLink", script_src)
        self.assertIn("appendFormattedText", script_src)
        self.assertIn("isSending", script_src)

        # Execute createSafeLink & appendFormattedText in Node.js with a minimal DOM stub
        js_harness = """
const fs = require('fs');
const vm = require('vm');

function makeNode(tag, text) {
    return {
        tag,
        textContent: text || '',
        children: [],
        appendChild(child) { this.children.push(child); },
    };
}

const fakeDoc = {
    getElementById() { return { addEventListener() {}, value: '' }; },
    querySelector() { return { getAttribute() { return 'test-csrf'; } }; },
    createTextNode(t) { return makeNode('#text', t); },
    createElement(tag) { return makeNode(tag.toUpperCase(), ''); },
};

const src = fs.readFileSync(process.argv[1], 'utf8');
const ctx = { document: fakeDoc, console, fetch: async () => ({}) };
vm.runInNewContext(src, ctx);

const root = makeNode('DIV');
ctx.appendFormattedText(
    root,
    'Fee for **2025-26**: [Mandatory Disclosure](https://www.kgkite.ac.in/doc.pdf) and **[Portal](https://www.kgkite.ac.in/admission/)**. Visit https://www.kgkite.ac.in/contact-us/. [bad](javascript:alert(1)) <script>x</script>'
);

function flatten(node) {
    if (node.tag === '#text') return node.textContent;
    if (node.tag === 'A') return `<A href="${node.href}" rel="${node.rel}" target="${node.target}">${node.textContent}</A>`;
    return `<${node.tag}>${node.children.map(flatten).join('')}</${node.tag}>`;
}
console.log(JSON.stringify({ rendered: flatten(root), count: root.children.length }));
"""
        proc = subprocess.run(
            ["node", "-e", js_harness, script_path],
            capture_output=True,
            text=True,
            check=True,
        )
        rendered = json.loads(proc.stdout)["rendered"]
        self.assertIn("<STRONG>2025-26</STRONG>", rendered)
        self.assertIn(
            '<A href="https://www.kgkite.ac.in/doc.pdf" rel="noopener noreferrer" target="_blank">Mandatory Disclosure</A>',
            rendered,
        )
        self.assertIn(
            '<STRONG><A href="https://www.kgkite.ac.in/admission/" rel="noopener noreferrer" target="_blank">Portal</A></STRONG>',
            rendered,
        )
        self.assertIn(
            '<A href="https://www.kgkite.ac.in/contact-us/" rel="noopener noreferrer" target="_blank">https://www.kgkite.ac.in/contact-us/</A>.',
            rendered,
        )
        self.assertNotIn('href="javascript:', rendered)
        self.assertIn("[bad](javascript:alert(1)) <script>x</script>", rendered)

    # ------------------------------------------------------------------
    # Regression Checks: Public APIs & Protected Admin Routes
    # ------------------------------------------------------------------
    def test_public_apis_and_admin_protection_intact(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        health_json = self.client.get("/health").get_json()
        self.assertEqual(health_json["status"], "healthy")
        self.assertEqual(health_json["database"], "connected")
        self.assertEqual(len(self.client.get("/api/courses").get_json()), 6)
        self.assertEqual(len(self.client.get("/api/eligibility").get_json()), 2)
        self.assertEqual(len(self.client.get("/api/faqs").get_json()), 2)
        self.assertEqual(len(self.client.get("/api/faqs?category=Scholarships").get_json()), 1)

        # Protected routes reject unauthenticated access
        self.assertEqual(self.client.get("/admin").status_code, 302)
        self.assertEqual(self.client.get("/api/admin/stats").status_code, 401)
        self.assertEqual(self.client.post("/api/faqs", json={"question": "Q", "answer": "A"}).status_code, 401)

        # Admin login/logout still works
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

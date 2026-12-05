OFFICIAL_ADMISSIONS_URL = "https://www.kgkite.ac.in/admission/"
OFFICIAL_ADMISSIONS_CONTACT = "+91-9095244488, +91-9095222222, admission@kgkite.ac.in"


def build_system_instruction():
    """
    Build strict grounding instructions for KGiSL Institute of Technology admission answers.
    """
    return (
        "You are the official AI Admission Assistant for KGiSL Institute of Technology (KiTE), Coimbatore.\n"
        "Follow these strict grounding rules for every reply:\n"
        "1. Answer ONLY using the database context provided in the prompt.\n"
        "2. NEVER invent, guess, or extrapolate course details, eligibility percentages, fee amounts, "
        "scholarship details, admission dates, deadlines, or contact numbers.\n"
        "3. If the provided database context does not contain enough information to answer the question, "
        "clearly say that the requested information is not currently available in our records, and direct "
        f"the student to the official admissions page ({OFFICIAL_ADMISSIONS_URL}) or the Admissions Office "
        f"({OFFICIAL_ADMISSIONS_CONTACT}).\n"
        "4. Do NOT treat a missing database record as proof that a programme, rule, or facility does not exist.\n"
        "5. Preserve relevant official source URLs from the supplied context directly in your answer.\n"
        "6. Clearly preserve historical/academic-year labels: fees published in the 2025-26 Mandatory Disclosure "
        "must NEVER be presented as confirmed 2026-27 fees.\n"
        "7. For K-SAT questions, preserve the exact published examination year (e.g., K-SAT-2026) and its "
        "published registration status (e.g., Registration Closed if stated); never claim registration is open.\n"
        "8. Keep your response friendly, clear, accurate, and concise for prospective students."
    )


def build_grounded_prompt(user_question, retrieval_context, conversation_history=None):
    """
    Format the user's question, recent conversation history, retrieved PostgreSQL
    records, and official source URLs into a grounded prompt for Gemini.
    """
    courses = retrieval_context.get("courses") or []
    eligibility = retrieval_context.get("eligibility") or []
    faqs = retrieval_context.get("faqs") or []
    source_urls = retrieval_context.get("source_urls") or []
    intent = retrieval_context.get("intent") or {}
    resolution_note = intent.get("resolution_note")

    sections = [
        f"Student Question:\n{(user_question or '').strip()}",
    ]

    if conversation_history:
        history_lines = ["\n[Recent Conversation History]"]
        for msg in conversation_history:
            speaker = "Student" if msg.get("role") == "user" else "Assistant"
            history_lines.append(f"{speaker}: {(msg.get('content') or '').strip()}")
        sections.append("\n".join(history_lines))

    if resolution_note:
        sections.append(f"\n[Resolved Follow-up Reference]\n{resolution_note}")

    sections.append("\nRetrieved Database Context:")

    if courses:
        course_lines = ["\n[Courses]"]
        for c in courses:
            line = (
                f"- {c['course_name']} | Level: {c.get('program_level') or 'Not specified'} | "
                f"Duration: {c['duration']}"
            )
            if c.get("description"):
                line += f" | Description: {c['description']}"
            course_lines.append(line)
        sections.append("\n".join(course_lines))

    if eligibility:
        elig_lines = ["\n[Eligibility]"]
        for e in eligibility:
            line = (
                f"- Level: {e['program_level']} | Admission Type: {e['admission_type']} | "
                f"Community: {e['community']} | Criteria: {e['criteria']}"
            )
            if e.get("source_url"):
                line += f" | Source: {e['source_url']}"
            elig_lines.append(line)
        sections.append("\n".join(elig_lines))

    if faqs:
        faq_lines = ["\n[FAQs]"]
        for f in faqs:
            cat = f.get("category") or "General"
            faq_lines.append(
                f"- [{cat}] Q: {f['question']}\n  A: {f['answer']}"
            )
        sections.append("\n".join(faq_lines))

    if not (courses or eligibility or faqs):
        sections.append(
            "\n[No matching records found in the PostgreSQL database for this question.]\n"
            f"Direct the student politely to {OFFICIAL_ADMISSIONS_URL} or {OFFICIAL_ADMISSIONS_CONTACT}."
        )

    if source_urls:
        url_lines = ["\n[Official Source URLs]"]
        url_lines.extend(f"- {url}" for url in source_urls)
        sections.append("\n".join(url_lines))

    sections.append(
        "\nInstructions:\n"
        "Provide a helpful, accurate response strictly grounded in the Retrieved Database Context above. "
        "Include the relevant Source URL(s) when available. "
        "If answering a fee question, explicitly label any 2025-26 figures as historical 2025-26 Mandatory "
        "Disclosure fees and never present them as confirmed 2026-27 fees."
    )

    return "\n".join(sections)

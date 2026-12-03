
import re
from flask import Blueprint, jsonify, request
from sqlalchemy import func, or_
from sqlalchemy.exc import SQLAlchemyError
from auth import admin_api_required, csrf_protected
from db import db, Course, Eligibility, FAQ

# Create API blueprint
api = Blueprint("api", __name__, url_prefix="/api")

# Common stop words excluded when extracting FAQ search keywords
FAQ_STOP_WORDS = {
    "a", "about", "an", "and", "any", "are", "as", "at", "be", "by", "can",
    "could", "do", "does", "for", "from", "get", "give", "had", "has", "have",
    "how", "i", "if", "in", "info", "information", "is", "it", "its", "know",
    "me", "my", "need", "needed", "of", "on", "or", "our", "please", "tell",
    "that", "the", "their", "there", "these", "they", "this", "to", "us",
    "want", "was", "we", "were", "what", "when", "where", "which", "who",
    "why", "will", "with", "would", "you", "your", "kgisl", "kite", "college",
    "institute", "technology", "faq", "faqs"
}

GREETING_PHRASES = {
    "hi", "hello", "hey", "hii", "helo",
    "good morning", "good afternoon", "good evening", "help"
}

# Common spelling and domain variations normalized before FAQ matching
FAQ_SPELLING_CORRECTIONS = {
    "admision": "admission",
    "addmission": "admission",
    "admisssion": "admission",
    "adress": "address",
    "addres": "address",
    "aplication": "application",
    "aply": "apply",
    "certificat": "certificate",
    "certificte": "certificate",
    "cntact": "contact",
    "contct": "contact",
    "counselling": "counseling",
    "doc": "document",
    "docs": "documents",
    "documet": "document",
    "documnt": "document",
    "eligiblity": "eligibility",
    "eligibilty": "eligibility",
    "eligibiltiy": "eligibility",
    "enrolment": "enrollment",
    "fess": "fees",
    "hostal": "hostel",
    "hostle": "hostel",
    "locaton": "location",
    "numbr": "number",
    "programme": "program",
    "programmes": "programs",
    "scolarship": "scholarship",
    "scholership": "scholarship",
    "scholorship": "scholarship",
    "tuiton": "tuition",
    "tution": "tuition",
    "waivr": "waiver",
}

# Secondary synonym expansions so differently worded questions still match
FAQ_SYNONYMS = {
    "fee": ["tuition", "cost", "charges", "amount", "payment"],
    "tuition": ["fee", "fees"],
    "cost": ["fee", "fees"],
    "charges": ["fee", "fees"],
    "apply": ["application", "admission", "procedure", "process"],
    "enroll": ["apply", "application", "admission"],
    "join": ["apply", "admission"],
    "process": ["apply", "application", "procedure"],
    "procedure": ["apply", "application", "process"],
    "document": ["certificate", "marks", "statement"],
    "certificate": ["document", "marks", "statement"],
    "marksheet": ["marks", "statement", "document"],
    "contact": ["phone", "number", "mobile", "call", "email", "enquiry"],
    "phone": ["contact", "number", "mobile", "landline"],
    "mobile": ["contact", "phone", "number"],
    "call": ["contact", "phone", "number"],
    "email": ["contact", "mail"],
    "address": ["location", "campus", "located"],
    "location": ["address", "campus", "located"],
    "where": ["address", "location", "campus", "located"],
    "scholarship": ["waiver", "concession", "ksat", "k-sat"],
    "ksat": ["k-sat", "scholarship", "assessment", "test"],
    "waiver": ["scholarship", "concession"],
    "hostel": ["accommodation", "stay", "rooms", "boys"],
    "accommodation": ["hostel", "stay", "rooms"],
    "stay": ["hostel", "accommodation"],
    "room": ["hostel", "accommodation", "capacity"],
    "lateral": ["diploma", "second"],
    "me_pg": ["m.e.", "m.e", "tancet", "postgraduate"],
}

# Keywords that indicate the user is asking an admission FAQ rather than a course list
FAQ_TOPIC_KEYWORDS = {
    "document", "documents", "doc", "docs", "certificate", "certificates",
    "fee", "fees", "fess", "tuition", "tution", "scholarship", "scholarships",
    "scholorship", "ksat", "hostel", "hostal", "hostle", "accommodation",
    "contact", "phone", "mobile", "number", "email", "address", "adress",
    "location", "apply", "application", "process", "procedure", "waiver",
    "marks", "marksheet", "transfer", "migration", "tancet", "faq", "faqs"
}


def _generate_word_variants(token):
    """
    Generate singular and plural variants for a normalized token.
    """
    variants = [token]

    if len(token) > 4 and token.endswith("ies"):
        variants.append(token[:-3] + "y")
    elif len(token) > 3 and token.endswith("y") and token[-2] not in "aeiou":
        variants.append(token[:-1] + "ies")
    elif len(token) > 4 and token.endswith(("ches", "shes", "sses", "xes", "zes")):
        variants.append(token[:-2])
    elif len(token) > 4 and token.endswith("es") and not token.endswith("ses"):
        variants.append(token[:-1])
        variants.append(token[:-2])
    elif len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        variants.append(token[:-1])
    elif len(token) >= 3 and not token.endswith("s"):
        if token.endswith(("s", "sh", "ch", "x", "z")):
            variants.append(token + "es")
        else:
            variants.append(token + "s")

    # Preserve insertion order while removing duplicates
    return list(dict.fromkeys(variants))


def _normalize_faq_phrase(message_text):
    """
    Normalize punctuation, abbreviations, and common spelling variations.
    """
    text = message_text.strip()

    # Preserve M.E. references before stop-word removal drops lowercase 'me'
    has_me_degree = bool(
        re.search(r"\bM\.?\s*E\.?\b", text)
        or re.search(r"\bm\.\s*e\.?\b", text.lower())
    )

    lowered = text.lower()
    lowered = re.sub(r"\bk[\s\-]+sat\b", "ksat", lowered)
    lowered = re.sub(r"\be[\s\-]+mail\b", "email", lowered)
    lowered = re.sub(r"\b1st\b", "first", lowered)
    lowered = re.sub(r"\b2nd\b", "second", lowered)
    lowered = re.sub(r"\bii\s+year\b", "second year", lowered)
    lowered = re.sub(r"\b(?:contact|phone|mobile)\s+no\.?\b", "contact number", lowered)
    lowered = re.sub(r"\bb\.?\s*e\.?\b", "be", lowered)
    lowered = re.sub(r"\bb\.?\s*tech\b", "btech", lowered)
    lowered = re.sub(r"\bb\.?\s*sc\b", "bsc", lowered)
    lowered = re.sub(r"\bm\.?\s*e\.?\b", "me_pg", lowered)

    cleaned = re.sub(r"[^a-z0-9_\s]", " ", lowered)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    corrected_tokens = [
        FAQ_SPELLING_CORRECTIONS.get(tok, tok)
        for tok in cleaned.split()
    ]

    if has_me_degree and "me_pg" not in corrected_tokens:
        corrected_tokens.append("me_pg")

    return " ".join(corrected_tokens), corrected_tokens


def _extract_faq_terms(message_text):
    """
    Extract primary keyword groups (with singular/plural forms) and secondary
    synonym terms for PostgreSQL FAQ search.
    Returns (cleaned_phrase, primary_groups, synonym_terms).
    """
    cleaned, tokens = _normalize_faq_phrase(message_text)

    meaningful = [
        t for t in tokens
        if (len(t) >= 2 or t == "k") and t not in FAQ_STOP_WORDS
    ]

    # Fall back to remaining non-stop question words (e.g. "where") only if empty
    if not meaningful:
        meaningful = [
            t for t in tokens
            if len(t) >= 3 and t not in {"the", "and", "for", "are", "you"}
        ]

    primary_groups = []
    synonym_terms = []
    seen_primary = set()
    seen_synonyms = set()

    for token in meaningful:
        if token in seen_primary:
            continue
        seen_primary.add(token)

        if token == "me_pg":
            variants = ["m.e.", "m.e", "me degree"]
        elif token == "ksat":
            variants = ["k-sat", "ksat"]
        elif token == "be":
            variants = ["b.e.", "b.e"]
        elif token == "btech":
            variants = ["b.tech", "btech"]
        elif token == "bsc":
            variants = ["b.sc", "bsc"]
        else:
            variants = _generate_word_variants(token)

        primary_groups.append(variants)

        # Collect synonym expansions from both the token and its singular base
        lookup_keys = [token] + [v for v in variants if v != token]
        for key in lookup_keys:
            for syn in FAQ_SYNONYMS.get(key, []):
                if syn not in seen_synonyms:
                    seen_synonyms.add(syn)
                    synonym_terms.append(syn)

    return cleaned, primary_groups, synonym_terms


def _find_best_faq(message_text):
    """
    Search FAQs in PostgreSQL using ILIKE filters and return the highest-scoring FAQ.
    Returns None if no sufficiently relevant match is found.
    """
    cleaned_phrase, primary_groups, synonym_terms = _extract_faq_terms(message_text)

    if not primary_groups and len(cleaned_phrase) < 3:
        return None

    filters = []
    if len(cleaned_phrase) >= 4:
        phrase_pattern = f"%{cleaned_phrase}%"
        filters.extend([
            FAQ.question.ilike(phrase_pattern),
            FAQ.answer.ilike(phrase_pattern),
            FAQ.category.ilike(phrase_pattern),
        ])

    search_terms = [term for group in primary_groups for term in group] + synonym_terms
    for term in dict.fromkeys(search_terms):
        if len(term) < 2:
            continue
        pattern = f"%{term}%"
        filters.extend([
            FAQ.question.ilike(pattern),
            FAQ.answer.ilike(pattern),
            FAQ.category.ilike(pattern),
        ])

    if not filters:
        return None

    candidates = FAQ.query.filter(or_(*filters)).all()
    if not candidates:
        return None

    best_faq = None
    best_score = 0

    for faq in candidates:
        q_text = (faq.question or "").lower()
        a_text = (faq.answer or "").lower()
        c_text = (faq.category or "").lower()

        score = 0
        direct_matched_groups = 0
        matched_in_question_or_category = False

        # Direct phrase or category match boost
        if len(cleaned_phrase) >= 4:
            if cleaned_phrase in q_text:
                score += 20
                matched_in_question_or_category = True
            if c_text and (cleaned_phrase == c_text or c_text in cleaned_phrase):
                score += 12
                matched_in_question_or_category = True

        for variants in primary_groups:
            group_best = 0
            group_hit_q_or_c = False

            for term in variants:
                word_regex = rf"(?<!\w){re.escape(term)}(?!\w)"
                term_score = 0

                if re.search(word_regex, q_text):
                    term_score += 8
                    group_hit_q_or_c = True
                elif len(term) >= 4 and term in q_text:
                    term_score += 4
                    group_hit_q_or_c = True

                if c_text and re.search(word_regex, c_text):
                    term_score += 7
                    group_hit_q_or_c = True
                elif c_text and len(term) >= 4 and term in c_text:
                    term_score += 4
                    group_hit_q_or_c = True

                if re.search(word_regex, a_text):
                    term_score += 3
                elif len(term) >= 5 and term in a_text:
                    term_score += 1

                if term_score > group_best:
                    group_best = term_score

            if group_best > 0:
                direct_matched_groups += 1
                if group_hit_q_or_c:
                    matched_in_question_or_category = True
                score += group_best

        # Require at least one direct keyword/category match so pure synonyms never hallucinate
        if direct_matched_groups == 0:
            continue

        # Add light bonus for secondary synonym terms only after a direct match exists
        for syn in synonym_terms:
            syn_regex = rf"(?<!\w){re.escape(syn)}(?!\w)"
            if re.search(syn_regex, q_text) or (c_text and re.search(syn_regex, c_text)):
                score += 3
                matched_in_question_or_category = True
            elif re.search(syn_regex, a_text):
                score += 1

        # Reject weak incidental single-word hits buried only in an answer
        if len(primary_groups) >= 2 and direct_matched_groups < 2 and not matched_in_question_or_category:
            continue

        if score > best_score:
            best_score = score
            best_faq = faq

    return best_faq if best_score >= 3 else None


# ---------------------------------
# Serialization & Validation Helpers
# ---------------------------------
def _serialize_course(course):
    return {
        "course_id": course.course_id,
        "course_name": course.course_name,
        "duration": course.duration,
        "description": course.description,
        "program_level": course.program_level,
    }


def _serialize_eligibility(record):
    return {
        "eligibility_id": record.eligibility_id,
        "program_level": record.program_level,
        "admission_type": record.admission_type,
        "community": record.community,
        "criteria": record.criteria,
        "source_url": record.source_url,
    }


def _serialize_faq(faq):
    return {
        "faq_id": faq.faq_id,
        "question": faq.question,
        "answer": faq.answer,
        "category": faq.category,
    }


def _validate_required_str(data, field_name, max_len=None):
    val = data.get(field_name)
    if not isinstance(val, str):
        return None, f"'{field_name}' is required and must be a string."
    cleaned = val.strip()
    if not cleaned:
        return None, f"'{field_name}' cannot be empty."
    if max_len and len(cleaned) > max_len:
        return None, f"'{field_name}' must not exceed {max_len} characters."
    return cleaned, None


def _validate_optional_str(data, field_name, max_len=None):
    val = data.get(field_name)
    if val is None:
        return None, None
    if not isinstance(val, str):
        return None, f"'{field_name}' must be a string."
    cleaned = val.strip()
    if max_len and len(cleaned) > max_len:
        return None, f"'{field_name}' must not exceed {max_len} characters."
    return (cleaned or None), None


def _validate_course_payload(data):
    if not isinstance(data, dict):
        return None, "Invalid JSON request body."

    course_name, err = _validate_required_str(data, "course_name", max_len=150)
    if err:
        return None, err

    duration, err = _validate_required_str(data, "duration", max_len=50)
    if err:
        return None, err

    description, err = _validate_optional_str(data, "description")
    if err:
        return None, err

    program_level, err = _validate_optional_str(data, "program_level", max_len=50)
    if err:
        return None, err

    return {
        "course_name": course_name,
        "duration": duration,
        "description": description,
        "program_level": program_level,
    }, None


def _validate_eligibility_payload(data):
    if not isinstance(data, dict):
        return None, "Invalid JSON request body."

    program_level, err = _validate_required_str(data, "program_level", max_len=50)
    if err:
        return None, err

    admission_type, err = _validate_required_str(data, "admission_type", max_len=100)
    if err:
        return None, err

    community, err = _validate_required_str(data, "community", max_len=100)
    if err:
        return None, err

    criteria, err = _validate_required_str(data, "criteria")
    if err:
        return None, err

    source_url, err = _validate_optional_str(data, "source_url", max_len=500)
    if err:
        return None, err

    if source_url and not (
        source_url.startswith("http://") or source_url.startswith("https://")
    ):
        return None, "'source_url' must start with http:// or https://."

    return {
        "program_level": program_level,
        "admission_type": admission_type,
        "community": community,
        "criteria": criteria,
        "source_url": source_url,
    }, None


def _validate_faq_payload(data):
    if not isinstance(data, dict):
        return None, "Invalid JSON request body."

    question, err = _validate_required_str(data, "question", max_len=500)
    if err:
        return None, err

    answer, err = _validate_required_str(data, "answer")
    if err:
        return None, err

    category, err = _validate_optional_str(data, "category", max_len=100)
    if err:
        return None, err

    return {
        "question": question,
        "answer": answer,
        "category": category,
    }, None


# ---------------------------------
# GET API: Admin dashboard summary counts
# ---------------------------------
@api.route("/admin/stats", methods=["GET"])
@admin_api_required
def get_admin_stats():
    try:
        return jsonify({
            "courses": Course.query.count(),
            "eligibility": Eligibility.query.count(),
            "faqs": FAQ.query.count(),
        }), 200
    except SQLAlchemyError:
        return jsonify({
            "error": "Database error occurred while retrieving dashboard statistics."
        }), 500


# ---------------------------------
# GET API: Retrieve all courses
# ---------------------------------
@api.route("/courses", methods=["GET"])
def get_courses():

    # Fetch all courses from PostgreSQL
    courses = Course.query.order_by(Course.course_id.asc()).all()

    # Convert database records into dictionaries
    course_list = [_serialize_course(course) for course in courses]

    # Return course details as JSON
    return jsonify(course_list)


# ---------------------------------
# Admin Course CRUD APIs
# ---------------------------------
@api.route("/courses", methods=["POST"])
@admin_api_required
@csrf_protected
def create_course():
    payload, err = _validate_course_payload(request.get_json(silent=True))
    if err:
        return jsonify({"error": err}), 400

    try:
        new_course = Course(**payload)
        db.session.add(new_course)
        db.session.commit()
        return jsonify({
            "message": "Course added successfully.",
            "course": _serialize_course(new_course),
        }), 201
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify({
            "error": "Database error occurred while saving the course."
        }), 500


@api.route("/courses/<int:course_id>", methods=["PUT"])
@admin_api_required
@csrf_protected
def update_course(course_id):
    course = db.session.get(Course, course_id)
    if not course:
        return jsonify({"error": "Course not found."}), 404

    payload, err = _validate_course_payload(request.get_json(silent=True))
    if err:
        return jsonify({"error": err}), 400

    try:
        course.course_name = payload["course_name"]
        course.duration = payload["duration"]
        course.description = payload["description"]
        course.program_level = payload["program_level"]
        db.session.commit()
        return jsonify({
            "message": "Course updated successfully.",
            "course": _serialize_course(course),
        }), 200
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify({
            "error": "Database error occurred while updating the course."
        }), 500


@api.route("/courses/<int:course_id>", methods=["DELETE"])
@admin_api_required
@csrf_protected
def delete_course(course_id):
    course = db.session.get(Course, course_id)
    if not course:
        return jsonify({"error": "Course not found."}), 404

    try:
        db.session.delete(course)
        db.session.commit()
        return jsonify({"message": "Course deleted successfully."}), 200
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify({
            "error": "Database error occurred while deleting the course."
        }), 500


# ---------------------------------
# GET API: Retrieve eligibility details
# ---------------------------------
@api.route("/eligibility", methods=["GET"])
def get_eligibility():

    # Fetch all eligibility records from PostgreSQL
    eligibility_records = Eligibility.query.order_by(Eligibility.eligibility_id.asc()).all()

    # Convert database records into dictionaries
    eligibility_list = [_serialize_eligibility(record) for record in eligibility_records]

    # Return eligibility details as JSON
    return jsonify(eligibility_list)


# ---------------------------------
# Admin Eligibility CRUD APIs
# ---------------------------------
@api.route("/eligibility", methods=["POST"])
@admin_api_required
@csrf_protected
def create_eligibility():
    payload, err = _validate_eligibility_payload(request.get_json(silent=True))
    if err:
        return jsonify({"error": err}), 400

    try:
        new_record = Eligibility(**payload)
        db.session.add(new_record)
        db.session.commit()
        return jsonify({
            "message": "Eligibility record added successfully.",
            "eligibility": _serialize_eligibility(new_record),
        }), 201
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify({
            "error": "Database error occurred while saving the eligibility record."
        }), 500


@api.route("/eligibility/<int:eligibility_id>", methods=["PUT"])
@admin_api_required
@csrf_protected
def update_eligibility(eligibility_id):
    record = db.session.get(Eligibility, eligibility_id)
    if not record:
        return jsonify({"error": "Eligibility record not found."}), 404

    payload, err = _validate_eligibility_payload(request.get_json(silent=True))
    if err:
        return jsonify({"error": err}), 400

    try:
        record.program_level = payload["program_level"]
        record.admission_type = payload["admission_type"]
        record.community = payload["community"]
        record.criteria = payload["criteria"]
        record.source_url = payload["source_url"]
        db.session.commit()
        return jsonify({
            "message": "Eligibility record updated successfully.",
            "eligibility": _serialize_eligibility(record),
        }), 200
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify({
            "error": "Database error occurred while updating the eligibility record."
        }), 500


@api.route("/eligibility/<int:eligibility_id>", methods=["DELETE"])
@admin_api_required
@csrf_protected
def delete_eligibility(eligibility_id):
    record = db.session.get(Eligibility, eligibility_id)
    if not record:
        return jsonify({"error": "Eligibility record not found."}), 404

    try:
        db.session.delete(record)
        db.session.commit()
        return jsonify({"message": "Eligibility record deleted successfully."}), 200
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify({
            "error": "Database error occurred while deleting the eligibility record."
        }), 500


# ---------------------------------
# GET API: Retrieve all FAQ records (with optional category filter)
# ---------------------------------
@api.route("/faqs", methods=["GET"])
def get_faqs():
    try:
        category = (request.args.get("category") or "").strip()

        # Fetch FAQ records from PostgreSQL, optionally filtered by category
        query = FAQ.query
        if category:
            query = query.filter(func.lower(FAQ.category) == category.lower())

        faqs = query.order_by(FAQ.faq_id.asc()).all()
        faq_list = [_serialize_faq(faq) for faq in faqs]

        return jsonify(faq_list), 200

    except SQLAlchemyError:
        return jsonify({
            "error": "Database error occurred while retrieving FAQs."
        }), 500


# ---------------------------------
# Admin FAQ CRUD APIs
# ---------------------------------
@api.route("/faqs", methods=["POST"])
@admin_api_required
@csrf_protected
def create_faq():
    payload, err = _validate_faq_payload(request.get_json(silent=True))
    if err:
        return jsonify({"error": err}), 400

    try:
        new_faq = FAQ(**payload)
        db.session.add(new_faq)
        db.session.commit()

        return jsonify({
            "message": "FAQ added successfully.",
            "faq": _serialize_faq(new_faq),
        }), 201

    except SQLAlchemyError:
        db.session.rollback()
        return jsonify({
            "error": "Database error occurred while saving the FAQ."
        }), 500


@api.route("/faqs/<int:faq_id>", methods=["PUT"])
@admin_api_required
@csrf_protected
def update_faq(faq_id):
    faq = db.session.get(FAQ, faq_id)
    if not faq:
        return jsonify({"error": "FAQ not found."}), 404

    payload, err = _validate_faq_payload(request.get_json(silent=True))
    if err:
        return jsonify({"error": err}), 400

    try:
        faq.question = payload["question"]
        faq.answer = payload["answer"]
        faq.category = payload["category"]
        db.session.commit()

        return jsonify({
            "message": "FAQ updated successfully.",
            "faq": _serialize_faq(faq),
        }), 200
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify({
            "error": "Database error occurred while updating the FAQ."
        }), 500


@api.route("/faqs/<int:faq_id>", methods=["DELETE"])
@admin_api_required
@csrf_protected
def delete_faq(faq_id):
    faq = db.session.get(FAQ, faq_id)
    if not faq:
        return jsonify({"error": "FAQ not found."}), 404

    try:
        db.session.delete(faq)
        db.session.commit()
        return jsonify({"message": "FAQ deleted successfully."}), 200
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify({
            "error": "Database error occurred while deleting the FAQ."
        }), 500


# ---------------------------------
# POST API: Receive chatbot messages
# ---------------------------------
@api.route("/chat", methods=["POST"])
def chat():

    # Get JSON data sent by the frontend
    data = request.get_json(silent=True) or {}

    # Extract the user's question
    message = data.get("message", "").strip()

    # Check whether the user entered a question
    if not message:
        return jsonify({
            "error": "Please enter a question."
        }), 400

    # Convert the question into lowercase
    user_question = message.lower()

    # Normalize punctuation
    normalized_question = (
        user_question
        .replace(".", " ")
        .replace("-", " ")
        .replace(",", " ")
        .replace("?", " ")
    )

    # Split the question into individual words
    question_words = normalized_question.split()

    # ---------------------------------
    # Identify programme level
    # ---------------------------------

    program_level = None

    if (
        "ug" in question_words
        or "undergraduate" in question_words
    ):
        program_level = "UG"

    elif (
        "pg" in question_words
        or "postgraduate" in question_words
    ):
        program_level = "PG"

    elif (
        "phd" in question_words
        or "doctoral" in question_words
        or "ph d" in normalized_question
    ):
        program_level = "Ph.D."

    # ---------------------------------
    # Identify course questions
    # ---------------------------------

    is_course_question = any(
        word in question_words
        for word in [
            "course",
            "courses",
            "program",
            "programs",
            "programme",
            "programmes",
            "degree",
            "degrees"
        ]
    )

    # ---------------------------------
    # Identify eligibility questions
    # ---------------------------------

    is_eligibility_question = any(
        word in question_words
        for word in [
            "eligibility",
            "eligible",
            "qualification",
            "qualifications",
            "requirement",
            "requirements"
        ]
    )

    # ---------------------------------
    # Identify community category
    # ---------------------------------

    community = None

    if "bc" in question_words:
        community = "BC"

    elif "mbc" in question_words:
        community = "MBC"

    elif (
        "oc" in question_words
        or "obc" in question_words
    ):
        community = "Other Communities"

    elif any(
        word in question_words
        for word in ["sc", "sca", "st"]
    ):
        community = "SC/SCA/ST"

    elif (
        "other" in question_words
        and "community" in question_words
    ):
        community = "Other Communities"

    # ---------------------------------
    # Identify admission type
    # ---------------------------------

    admission_type = None

    if "lateral" in question_words:
        admission_type = "Lateral Entry"

    elif (
        "first" in question_words
        and "year" in question_words
    ):
        admission_type = "First Year"

    # Identify explicit FAQ requests or FAQ-topic questions (fees, docs, hostel, etc.)
    is_explicit_faq_request = any(
        word in question_words
        for word in ["faq", "faqs"]
    )

    has_faq_topic_intent = any(
        FAQ_SPELLING_CORRECTIONS.get(word, word) in FAQ_TOPIC_KEYWORDS
        for word in question_words
    ) or bool(re.search(r"\bk[\s\-]*sat\b", user_question))

    # ---------------------------------
    # Handle eligibility questions
    # ---------------------------------

    if is_eligibility_question and not is_explicit_faq_request:

        # Retrieve UG eligibility records
        eligibility_query = Eligibility.query.filter_by(
            program_level="UG"
        )

        # Filter by community if specified
        if community:
            eligibility_query = eligibility_query.filter_by(
                community=community
            )

        # Filter by admission type if specified
        if admission_type:
            eligibility_query = eligibility_query.filter_by(
                admission_type=admission_type
            )

        # Fetch matching records
        records = eligibility_query.all()

        # Prepare chatbot response
        if records:

            response = (
                "Here are the KGiSL admission eligibility details:\n"
            )

            for record in records:

                response += (
                    f"\nAdmission Type: {record.admission_type}\n"
                    f"Community: {record.community}\n"
                    f"Criteria: {record.criteria}\n"
                    f"Source: {record.source_url}\n"
                )

        else:

            response = (
                "Sorry, no matching eligibility information "
                "is currently available in our database."
            )

    # ---------------------------------
    # Handle course and programme questions
    # ---------------------------------

    elif (is_course_question or (program_level and not has_faq_topic_intent)) and not is_explicit_faq_request:

        # Filter programmes based on requested level
        if program_level:

            courses = Course.query.filter_by(
                program_level=program_level
            ).all()

        else:

            courses = Course.query.all()

        # Check whether programmes exist
        if courses:

            course_details = []

            # Extract programme details
            for course in courses:

                course_details.append(
                    f"{course.course_name} - "
                    f"Duration: {course.duration} - "
                    f"Level: {course.program_level or 'Not specified'}"
                )

            # Prepare response
            if program_level:

                response = (
                    f"Here are the {program_level} programmes "
                    "available in our database:\n"
                    + "\n".join(course_details)
                )

            else:

                response = (
                    "Here are the programmes stored in our database:\n"
                    + "\n".join(course_details)
                )

        else:

            if program_level:

                response = (
                    f"Sorry, no {program_level} programme information "
                    "is currently available."
                )

            else:

                response = (
                    "Sorry, no programme information is currently available."
                )

    # ---------------------------------
    # Handle admission FAQ & general questions
    # ---------------------------------

    else:

        cleaned_greeting = re.sub(r"[^a-z\s]", "", user_question).strip()

        if cleaned_greeting in GREETING_PHRASES:

            response = (
                "Welcome to KGiSL Admission Chatbot!\n"
                "I can help you with:\n"
                "1. UG, PG and Ph.D. programmes\n"
                "2. Admission eligibility\n"
                "3. First-year admission requirements\n"
                "4. Lateral-entry requirements\n"
                "5. General admission FAQs (fees, scholarships, hostel, transport, process)"
            )

        else:

            try:
                matched_faq = _find_best_faq(message)
            except SQLAlchemyError:
                return jsonify({
                    "error": "Unable to search FAQs right now due to a database error."
                }), 500

            if matched_faq:
                if matched_faq.category:
                    response = (
                        f"{matched_faq.category} FAQ: {matched_faq.question}\n\n"
                        f"{matched_faq.answer}"
                    )
                else:
                    response = (
                        f"{matched_faq.question}\n\n"
                        f"{matched_faq.answer}"
                    )
            else:
                response = (
                    "I'm sorry, I couldn't find a matching answer in our admission FAQs.\n"
                    "Could you please rephrase your question or ask about KGiSL courses, "
                    "eligibility, fees, admission process, hostel, transport, or scholarships?"
                )

    # ---------------------------------
    # Return chatbot response as JSON
    # ---------------------------------

    return jsonify({
        "user_message": message,
        "bot_response": response
    }), 200

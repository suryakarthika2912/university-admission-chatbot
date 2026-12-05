
import logging
import re
from flask import Blueprint, jsonify, request
from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from auth import admin_api_required, csrf_protected, get_csrf_token
from db import db, Course, Eligibility, FAQ
from rate_limiter import rate_limit
from services.conversation_service import (
    MAX_CONTEXT_MESSAGES,
    get_active_conversation,
    get_conversation_history_for_client,
    get_recent_messages,
    reset_active_conversation,
    save_chat_turn,
)
from services.gemini_service import generate_response
from services.prompt_builder import build_grounded_prompt, build_system_instruction
from services.retrieval_service import (
    is_greeting,
    retrieve_admission_context,
)

logger = logging.getLogger(__name__)
MAX_CHAT_MESSAGE_LENGTH = 1000

# Create API blueprint
api = Blueprint("api", __name__, url_prefix="/api")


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
    except SQLAlchemyError as exc:
        logger.error("Failed to retrieve admin stats: %s", type(exc).__name__)
        return jsonify({
            "error": "Database error occurred while retrieving dashboard statistics."
        }), 500


# ---------------------------------
# GET API: Retrieve all courses
# ---------------------------------
@api.route("/courses", methods=["GET"])
@rate_limit("public_read", "PUBLIC_READ_RATE_LIMIT_PER_MINUTE", 60)
def get_courses():
    try:
        # Fetch all courses from PostgreSQL
        courses = Course.query.order_by(Course.course_id.asc()).all()

        # Convert database records into dictionaries
        course_list = [_serialize_course(course) for course in courses]

        # Return course details as JSON
        return jsonify(course_list), 200
    except SQLAlchemyError as exc:
        logger.error("Failed to retrieve courses: %s", type(exc).__name__)
        return jsonify({
            "error": "Database error occurred while retrieving courses."
        }), 500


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
@rate_limit("public_read", "PUBLIC_READ_RATE_LIMIT_PER_MINUTE", 60)
def get_eligibility():
    try:
        # Fetch all eligibility records from PostgreSQL
        eligibility_records = Eligibility.query.order_by(Eligibility.eligibility_id.asc()).all()

        # Convert database records into dictionaries
        eligibility_list = [_serialize_eligibility(record) for record in eligibility_records]

        # Return eligibility details as JSON
        return jsonify(eligibility_list), 200
    except SQLAlchemyError as exc:
        logger.error("Failed to retrieve eligibility records: %s", type(exc).__name__)
        return jsonify({
            "error": "Database error occurred while retrieving eligibility records."
        }), 500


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
@rate_limit("public_read", "PUBLIC_READ_RATE_LIMIT_PER_MINUTE", 60)
def get_faqs():
    try:
        category = (request.args.get("category") or "").strip()
        if len(category) > 100:
            return jsonify({
                "error": "'category' filter must not exceed 100 characters."
            }), 400

        # Fetch FAQ records from PostgreSQL, optionally filtered by category
        query = FAQ.query
        if category:
            query = query.filter(func.lower(FAQ.category) == category.lower())

        faqs = query.order_by(FAQ.faq_id.asc()).all()
        faq_list = [_serialize_faq(faq) for faq in faqs]

        return jsonify(faq_list), 200

    except SQLAlchemyError as exc:
        logger.error("Failed to retrieve FAQs: %s", type(exc).__name__)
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


def _build_deterministic_fallback(retrieval_context):
    """
    Build a deterministic keyword-based response from retrieved PostgreSQL records
    when Gemini is unavailable or returns an error.
    """
    intent = retrieval_context["intent"]
    courses = retrieval_context["courses"]
    eligibility_records = retrieval_context["eligibility"]
    faqs = retrieval_context["faqs"]
    program_level = intent["program_level"]

    # 1. Handle eligibility questions
    if intent["is_eligibility_question"] and not intent["is_explicit_faq_request"]:
        if eligibility_records:
            response = "Here are the KGiSL admission eligibility details:\n"
            for record in eligibility_records:
                response += (
                    f"\nAdmission Type: {record['admission_type']}\n"
                    f"Community: {record['community']}\n"
                    f"Criteria: {record['criteria']}\n"
                    f"Source: {record['source_url']}\n"
                )
            return response
        return (
            "Sorry, no matching eligibility information "
            "is currently available in our database."
        )

    # 2. Prioritize fee and FAQ-topic queries over course listings
    if intent.get("is_fee_question") or (
        intent.get("has_faq_topic_intent") and faqs
    ):
        if faqs:
            best_faq = faqs[0]
            if best_faq.get("category"):
                return (
                    f"{best_faq['category']} FAQ: {best_faq['question']}\n\n"
                    f"{best_faq['answer']}"
                )
            return f"{best_faq['question']}\n\n{best_faq['answer']}"
        return (
            "I'm sorry, I couldn't find fee details matching your question in our records.\n"
            "Please contact our Admissions Office at +91-9095244488 / admission@kgkite.ac.in "
            "(https://www.kgkite.ac.in/admission/) for confirmed academic-year fee information."
        )

    # 3. Handle course and programme questions (including resolved follow-ups)
    resolved_course = intent.get("resolved_course")
    if resolved_course is not None and courses:
        course = courses[0]
        desc = course.get("description") or "No additional description is currently available in our database."
        return (
            f"{course['course_name']}\n"
            f"Level: {course['program_level'] or 'Not specified'}\n"
            f"Duration: {course['duration']}\n"
            f"Details: {desc}"
        )

    if (
        intent["is_course_question"]
        or (program_level and not intent["has_faq_topic_intent"])
    ) and not intent["is_explicit_faq_request"]:
        if courses:
            course_details = [
                f"{idx}. {course['course_name']} - "
                f"Duration: {course['duration']} - "
                f"Level: {course['program_level'] or 'Not specified'}"
                for idx, course in enumerate(courses, start=1)
            ]
            if program_level:
                return (
                    f"Here are the {program_level} programmes "
                    "available in our database:\n"
                    + "\n".join(course_details)
                )
            return (
                "Here are the programmes stored in our database:\n"
                + "\n".join(course_details)
            )
        if program_level:
            return (
                f"Sorry, no {program_level} programme information "
                "is currently available."
            )
        return "Sorry, no matching programme information is currently available."

    # 4. Handle matched FAQ records
    if faqs:
        best_faq = faqs[0]
        if best_faq.get("category"):
            return (
                f"{best_faq['category']} FAQ: {best_faq['question']}\n\n"
                f"{best_faq['answer']}"
            )
        return f"{best_faq['question']}\n\n{best_faq['answer']}"

    # 4. Handle direct course-name queries even without the word "course"
    if courses:
        course_details = [
            f"{course['course_name']} - "
            f"Duration: {course['duration']} - "
            f"Level: {course['program_level'] or 'Not specified'}"
            for course in courses
        ]
        return (
            "Here are the matching programmes stored in our database:\n"
            + "\n".join(course_details)
        )

    # 5. Polite response when no matching records are found
    return (
        "I'm sorry, I couldn't find a matching answer in our admission records.\n"
        "Could you please rephrase your question, or contact our Admissions Office at "
        "+91-9095244488 / admission@kgkite.ac.in (https://www.kgkite.ac.in/admission/)?"
    )


# ---------------------------------
# GET API: Retrieve current session's active chat history
# ---------------------------------
@api.route("/chat/history", methods=["GET"])
@rate_limit("public_read", "PUBLIC_READ_RATE_LIMIT_PER_MINUTE", 60)
def chat_history():
    messages, db_err = get_conversation_history_for_client()
    if db_err:
        return jsonify({
            "error": "Unable to load conversation history right now."
        }), 500

    return jsonify({
        "messages": messages,
        "csrf_token": get_csrf_token(),
    }), 200


# ---------------------------------
# POST API: Reset active conversation for current session
# ---------------------------------
@api.route("/chat/reset", methods=["POST"])
@rate_limit("chat_reset", "RESET_RATE_LIMIT_PER_MINUTE", 15)
@csrf_protected
def reset_chat():
    new_conv, db_err = reset_active_conversation()
    if db_err or new_conv is None:
        return jsonify({
            "error": "Unable to clear the conversation right now due to a database error."
        }), 500

    return jsonify({
        "message": "Started a new conversation.",
        "csrf_token": get_csrf_token(),
    }), 200


# ---------------------------------
# POST API: Receive chatbot messages
# ---------------------------------
@api.route("/chat", methods=["POST"])
@rate_limit("chat", "CHAT_RATE_LIMIT_PER_MINUTE", 20)
def chat():

    # Validate JSON payload shape
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({
            "error": "Invalid JSON request body."
        }), 400

    # Extract and sanitize the user's question
    raw_message = data.get("message", "")
    if not isinstance(raw_message, str):
        return jsonify({
            "error": "'message' must be a string."
        }), 400

    message = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", raw_message).strip()

    # Check whether the user entered a question and enforce length limit
    if not message:
        return jsonify({
            "error": "Please enter a question."
        }), 400

    if len(message) > MAX_CHAT_MESSAGE_LENGTH:
        return jsonify({
            "error": f"Question is too long. Please keep it within {MAX_CHAT_MESSAGE_LENGTH} characters."
        }), 400

    # Ensure active session-isolated conversation and fetch bounded recent history
    try:
        conversation = get_active_conversation(create=True)
        recent_history = get_recent_messages(conversation, limit=MAX_CONTEXT_MESSAGES)
    except SQLAlchemyError as exc:
        logger.error("Conversation load error in /api/chat: %s", type(exc).__name__)
        return jsonify({
            "error": "Unable to access conversation history right now due to a database error."
        }), 500

    # Return welcome message directly for simple greetings
    if is_greeting(message):
        response = (
            "Welcome to KGiSL Admission Chatbot!\n"
            "I can help you with:\n"
            "1. UG, PG and Ph.D. programmes\n"
            "2. Admission eligibility\n"
            "3. First-year admission requirements\n"
            "4. Lateral-entry requirements\n"
            "5. General admission FAQs (fees, scholarships, hostel, contact, process)"
        )
        save_chat_turn(conversation, message, response)
        return jsonify({
            "user_message": message,
            "bot_response": response
        }), 200

    # 1. Retrieve relevant PostgreSQL records using message + bounded conversation history
    retrieval_context = retrieve_admission_context(message, history=recent_history)
    if retrieval_context["db_error"]:
        return jsonify({
            "error": "Unable to search admission records right now due to a database error."
        }), 500

    # 2. Build grounded prompt with conversation history and attempt Gemini generation
    system_instruction = build_system_instruction()
    grounded_prompt = build_grounded_prompt(
        message,
        retrieval_context,
        conversation_history=recent_history,
    )
    gemini_result = generate_response(
        prompt=grounded_prompt,
        system_instruction=system_instruction,
    )

    # 3. Use Gemini response when available, otherwise fall back deterministically
    if gemini_result["success"] and gemini_result["text"]:
        response = gemini_result["text"]
    else:
        response = _build_deterministic_fallback(retrieval_context)

    # 4. Persist turn to PostgreSQL for future follow-ups and page-refresh continuity
    save_chat_turn(conversation, message, response)

    return jsonify({
        "user_message": message,
        "bot_response": response
    }), 200


from flask import Blueprint, jsonify, request
from db import Course, Eligibility

# Create API blueprint
api = Blueprint("api", __name__, url_prefix="/api")


# ---------------------------------
# GET API: Retrieve all courses
# ---------------------------------
@api.route("/courses", methods=["GET"])
def get_courses():

    # Fetch all courses from PostgreSQL
    courses = Course.query.all()

    # Store course details
    course_list = []

    # Convert database records into dictionaries
    for course in courses:
        course_list.append({
            "course_id": course.course_id,
            "course_name": course.course_name,
            "duration": course.duration,
            "description": course.description,
            "program_level": course.program_level
        })

    # Return course details as JSON
    return jsonify(course_list)


# ---------------------------------
# GET API: Retrieve eligibility details
# ---------------------------------
@api.route("/eligibility", methods=["GET"])
def get_eligibility():

    # Fetch all eligibility records from PostgreSQL
    eligibility_records = Eligibility.query.all()

    # Store eligibility details
    eligibility_list = []

    # Convert database records into dictionaries
    for record in eligibility_records:
        eligibility_list.append({
            "eligibility_id": record.eligibility_id,
            "program_level": record.program_level,
            "admission_type": record.admission_type,
            "community": record.community,
            "criteria": record.criteria,
            "source_url": record.source_url
        })

    # Return eligibility details as JSON
    return jsonify(eligibility_list)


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

    # ---------------------------------
    # Handle eligibility questions
    # ---------------------------------

    if is_eligibility_question:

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

    elif is_course_question or program_level:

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
    # Handle unsupported questions
    # ---------------------------------

    else:

        response = (
            "Welcome to KGiSL Admission Chatbot!\n"
            "I can help you with:\n"
            "1. UG, PG and Ph.D. programmes\n"
            "2. Admission eligibility\n"
            "3. First-year admission requirements\n"
            "4. Lateral-entry requirements"
        )

    # ---------------------------------
    # Return chatbot response as JSON
    # ---------------------------------

    return jsonify({
        "user_message": message,
        "bot_response": response
    }), 200

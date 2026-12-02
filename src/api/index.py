
from flask import Blueprint, jsonify, request
from db import Course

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

    # Normalize punctuation for programme-level detection
    normalized_question = (
        user_question
        .replace(".", " ")
        .replace("-", " ")
    )

    # Split the question into individual words
    question_words = normalized_question.split()

    # Initialize programme level
    program_level = None

    # Identify UG programmes
    if (
        "ug" in question_words
        or "undergraduate" in question_words
    ):
        program_level = "UG"

    # Identify PG programmes
    elif (
        "pg" in question_words
        or "postgraduate" in question_words
    ):
        program_level = "PG"

    # Identify Ph.D. programmes
    elif (
        "phd" in question_words
        or "doctoral" in question_words
        or "ph d" in normalized_question
    ):
        program_level = "Ph.D."

    # Check whether the question is about courses or programmes
    is_course_question = any(
        word in user_question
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

    # Check whether programme information is requested
    if is_course_question or program_level:

        # Filter programmes based on the requested level
        if program_level:

            # Retrieve matching programmes from PostgreSQL
            courses = Course.query.filter_by(
                program_level=program_level
            ).all()

        else:

            # Retrieve all programmes from PostgreSQL
            courses = Course.query.all()

        # Check whether programmes exist
        if courses:

            # Prepare programme details
            course_details = []

            # Extract details of each programme
            for course in courses:

                # Add course name, duration and programme level
                course_details.append(
                    f"{course.course_name} - "
                    f"Duration: {course.duration} - "
                    f"Level: {course.program_level or 'Not specified'}"
                )

            # Create response for filtered programmes
            if program_level:

                response = (
                    f"Here are the {program_level} programmes "
                    "available in our database:\n"
                    + "\n".join(course_details)
                )

            else:

                # Create response for all programmes
                response = (
                    "Here are the programmes stored in our database:\n"
                    + "\n".join(course_details)
                )

        else:

            # Response when no matching programmes are found
            if program_level:
                response = (
                    f"Sorry, no {program_level} programme information "
                    "is currently available."
                )
            else:
                response = (
                    "Sorry, no programme information is currently available."
                )

    else:

        # Default response for unsupported questions
        response = (
            "I can help you with KGiSL programmes. "
            "Ask me about UG, PG or Ph.D. programmes."
        )

    # Return the chatbot response as JSON
    return jsonify({
        "user_message": message,
        "bot_response": response
    }), 200

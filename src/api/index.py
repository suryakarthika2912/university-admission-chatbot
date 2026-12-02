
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
            "description": course.description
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

    # Check whether the question is about courses
    if any(word in user_question for word in ["course", "courses", "program", "programs"]):

        # Retrieve all courses from PostgreSQL
        courses = Course.query.all()

        # Check whether courses exist in the database
        if courses:

            # Prepare a course information response
            course_details = []

            # Extract details of each course
            for course in courses:
                course_details.append(
                    f"{course.course_name} - Duration: {course.duration}"
                )

            # Create the chatbot response
            response = "Here are the courses stored in our database:\n" + "\n".join(course_details)

        else:
            # Response when no courses are available
            response = "Sorry, no course information is currently available."

    else:
        # Default response for other questions
        response = (
            "Thank you for your question! "
            "Please ask me about available courses."
        )

    # Return the chatbot response as JSON
    return jsonify({
        "user_message": message,
        "bot_response": response
    }), 200


   
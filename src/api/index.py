
from flask import Blueprint, jsonify
from db import Course

# Create API blueprint
api = Blueprint("api", __name__, url_prefix="/api")


# Get all courses
@api.route("/courses", methods=["GET"])
def get_courses():
    courses = Course.query.all()

    course_list = []

    for course in courses:
        course_list.append({
            "course_id": course.course_id,
            "course_name": course.course_name,
            "duration": course.duration,
            "description": course.description
        })

    return jsonify(course_list)
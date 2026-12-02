
from flask_sqlalchemy import SQLAlchemy

# Initialize SQLAlchemy
db = SQLAlchemy()


# Course database model
class Course(db.Model):
    __tablename__ = "courses"

    # Unique ID for each course
    course_id = db.Column(db.Integer, primary_key=True)

    # Name of the course
    course_name = db.Column(db.String(150), nullable=False)

    # Course duration
    duration = db.Column(db.String(50), nullable=False)

    # Course description
    description = db.Column(db.Text)

    # Programme level: UG, PG or Ph.D.
    program_level = db.Column(db.String(50), nullable=True)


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
    
    
# Eligibility database model
class Eligibility(db.Model):
    __tablename__ = "eligibility"

    # Unique ID for each eligibility record
    eligibility_id = db.Column(db.Integer, primary_key=True)

    # Programme category (UG, PG, Ph.D.)
    program_level = db.Column(db.String(50), nullable=False)

    # Admission type (First Year or Lateral Entry)
    admission_type = db.Column(db.String(100), nullable=False)

    # Community category
    community = db.Column(db.String(100), nullable=False)

    # Eligibility requirements
    criteria = db.Column(db.Text, nullable=False)

    # Official information source
    source_url = db.Column(db.String(500))


# FAQ database model
class FAQ(db.Model):
    __tablename__ = "faqs"

    # Unique ID for each FAQ record
    faq_id = db.Column(db.Integer, primary_key=True)

    # Frequently asked question
    question = db.Column(db.String(500), nullable=False)

    # Detailed answer for the question
    answer = db.Column(db.Text, nullable=False)

    # Optional category (e.g., Admissions, Fees, Hostel, Transport, Placements)
    category = db.Column(db.String(100))



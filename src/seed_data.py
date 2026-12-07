import logging

from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError

from db import Course, Eligibility, FAQ, db
from seed_faqs import SEED_FAQS

logger = logging.getLogger(__name__)

SEED_COURSES = [
    {
        "course_name": "B.E. Computer Science and Engineering",
        "duration": "4 years",
        "description": "Undergraduate programme listed on the official KGiSL website.",
        "program_level": "UG",
    },
    {
        "course_name": "B.E. Electronics and Communication Engineering",
        "duration": "4 years",
        "description": "Undergraduate programme listed on the official KGiSL website.",
        "program_level": "UG",
    },
    {
        "course_name": "B.E. Mechanical Engineering",
        "duration": "4 years",
        "description": "Undergraduate programme listed on the official KGiSL website.",
        "program_level": "UG",
    },
    {
        "course_name": "B.Tech. Artificial Intelligence and Data Science",
        "duration": "4 years",
        "description": "Undergraduate programme listed on the official KGiSL website.",
        "program_level": "UG",
    },
    {
        "course_name": "B.Tech. Computer Science and Business Systems",
        "duration": "4 years",
        "description": "Undergraduate programme listed on the official KGiSL website.",
        "program_level": "UG",
    },
    {
        "course_name": "B.Tech. Information Technology",
        "duration": "4 years",
        "description": "Undergraduate programme listed on the official KGiSL website.",
        "program_level": "UG",
    },
    {
        "course_name": "B.E. CSE (Artificial Intelligence and Machine Learning)",
        "duration": "4 years",
        "description": "Undergraduate programme listed on the official KGiSL website.",
        "program_level": "UG",
    },
    {
        "course_name": "B.E. CSE (Cybersecurity)",
        "duration": "4 years",
        "description": "Undergraduate programme listed on the official KGiSL website.",
        "program_level": "UG",
    },
    {
        "course_name": "B.E. Robotics & Automation",
        "duration": "4 years",
        "description": "Undergraduate programme listed on the official KGiSL website.",
        "program_level": "UG",
    },
    {
        "course_name": "M.E. Computer Science and Engineering",
        "duration": "2 years",
        "description": "Postgraduate programme at KGiSL Institute of Technology.",
        "program_level": "PG",
    },
    {
        "course_name": "M.E. Applied Electronics",
        "duration": "2 years",
        "description": "Postgraduate programme at KGiSL Institute of Technology.",
        "program_level": "PG",
    },
    {
        "course_name": "Master of Business Administration",
        "duration": "2 years",
        "description": "Postgraduate programme at KGiSL Institute of Technology.",
        "program_level": "PG",
    },
    {
        "course_name": "Ph.D. Electronics and Communication Engineering",
        "duration": "Minimum 3 years full-time / 4 years part-time",
        "description": "Doctoral programme at KGiSL Institute of Technology.",
        "program_level": "Ph.D.",
    },
    {
        "course_name": "Ph.D. Computer Science and Engineering",
        "duration": "Minimum 3 years full-time / 4 years part-time",
        "description": "Doctoral programme at KGiSL Institute of Technology.",
        "program_level": "Ph.D.",
    },
    {
        "course_name": "Ph.D. Information Technology",
        "duration": "3 years",
        "description": "Doctoral programme at KGiSL Institute of Technology.",
        "program_level": "Ph.D.",
    },
    {
        "course_name": "Ph.D. Mechanical Engineering",
        "duration": "Not verified",
        "description": "Doctoral programme listed on the official KGiSL website.",
        "program_level": "Ph.D.",
    },
]

SEED_ELIGIBILITY = [
    {
        "program_level": "UG",
        "admission_type": "First Year",
        "community": "Other Communities",
        "criteria": (
            "Pass in 12th standard or equivalent with at least 50% aggregate marks "
            "in Mathematics, Physics and Chemistry."
        ),
        "source_url": "https://www.kgkite.ac.in/admission/",
    },
    {
        "program_level": "UG",
        "admission_type": "First Year",
        "community": "BC",
        "criteria": (
            "Pass in 12th standard or equivalent with at least 45% aggregate marks "
            "in Mathematics, Physics and Chemistry."
        ),
        "source_url": "https://www.kgkite.ac.in/admission/",
    },
    {
        "program_level": "UG",
        "admission_type": "First Year",
        "community": "MBC",
        "criteria": (
            "Pass in 12th standard or equivalent with at least 40% aggregate marks "
            "in Mathematics, Physics and Chemistry."
        ),
        "source_url": "https://www.kgkite.ac.in/admission/",
    },
    {
        "program_level": "UG",
        "admission_type": "First Year",
        "community": "SC/SCA/ST",
        "criteria": (
            "Pass in 12th standard or equivalent with at least 40% aggregate marks "
            "in Mathematics, Physics and Chemistry."
        ),
        "source_url": "https://www.kgkite.ac.in/admission/",
    },
    {
        "program_level": "UG",
        "admission_type": "Lateral Entry",
        "community": "Other Communities",
        "criteria": (
            "The official admission page specifies 55% and accepts relevant three-year "
            "Diploma qualifications or a recognized B.Sc. degree of at least three years "
            "with Mathematics as a subject. Confirm the applicable qualification-specific "
            "rule with admissions."
        ),
        "source_url": "https://www.kgkite.ac.in/admission/",
    },
    {
        "program_level": "UG",
        "admission_type": "Lateral Entry",
        "community": "BC",
        "criteria": (
            "At least 50% aggregate marks in the final-year Diploma examination "
            "or final-year B.Sc. degree course."
        ),
        "source_url": "https://www.kgkite.ac.in/admission/",
    },
    {
        "program_level": "UG",
        "admission_type": "Lateral Entry",
        "community": "MBC",
        "criteria": (
            "At least 45% aggregate marks in the final-year Diploma examination "
            "or final-year B.Sc. degree course."
        ),
        "source_url": "https://www.kgkite.ac.in/admission/",
    },
    {
        "program_level": "UG",
        "admission_type": "Lateral Entry",
        "community": "SC/SCA/ST",
        "criteria": (
            "At least 40% marks in the Diploma course or B.Sc. degree course."
        ),
        "source_url": "https://www.kgkite.ac.in/admission/",
    },
]


def seed_database_if_empty():
    """
    Populate initial Course, Eligibility, and FAQ records only when each table is empty.
    Safe for repeated production WSGI startups without duplicating or overriding admin edits.
    Must be called within an active Flask application context.
    """
    summary = {"courses": 0, "eligibility": 0, "faqs": 0}

    try:
        if Course.query.count() == 0:
            db.session.add_all(Course(**item) for item in SEED_COURSES)
            summary["courses"] = len(SEED_COURSES)

        if Eligibility.query.count() == 0:
            db.session.add_all(Eligibility(**item) for item in SEED_ELIGIBILITY)
            summary["eligibility"] = len(SEED_ELIGIBILITY)

        if FAQ.query.count() == 0:
            db.session.add_all(FAQ(**item) for item in SEED_FAQS)
            summary["faqs"] = len(SEED_FAQS)

        if any(summary.values()):
            db.session.commit()
            logger.info(
                "Seeded initial records (courses=%d, eligibility=%d, faqs=%d).",
                summary["courses"],
                summary["eligibility"],
                summary["faqs"],
            )
        return summary
    except SQLAlchemyError as exc:
        db.session.rollback()
        logger.error("Database seed error: %s", type(exc).__name__)
        raise


def seed_all():
    """
    Idempotently insert any missing Course, Eligibility, and FAQ records by key.
    Safe to execute manually multiple times from CLI.
    """
    from app import create_app

    app = create_app()
    with app.app_context():
        db.create_all()
        inserted = {"courses": 0, "eligibility": 0, "faqs": 0}

        try:
            for item in SEED_COURSES:
                exists = Course.query.filter(
                    func.lower(Course.course_name) == item["course_name"].lower()
                ).first()
                if not exists:
                    db.session.add(Course(**item))
                    inserted["courses"] += 1

            for item in SEED_ELIGIBILITY:
                exists = Eligibility.query.filter_by(
                    program_level=item["program_level"],
                    admission_type=item["admission_type"],
                    community=item["community"],
                ).first()
                if not exists:
                    db.session.add(Eligibility(**item))
                    inserted["eligibility"] += 1

            for item in SEED_FAQS:
                exists = FAQ.query.filter(
                    func.lower(FAQ.question) == item["question"].strip().lower()
                ).first()
                if not exists:
                    db.session.add(FAQ(**item))
                    inserted["faqs"] += 1

            db.session.commit()
            print(
                f"Seed complete: inserted courses={inserted['courses']}, "
                f"eligibility={inserted['eligibility']}, faqs={inserted['faqs']}. "
                f"Totals: courses={Course.query.count()}, "
                f"eligibility={Eligibility.query.count()}, faqs={FAQ.query.count()}."
            )
        except SQLAlchemyError as exc:
            db.session.rollback()
            raise RuntimeError(f"Database error while seeding data: {type(exc).__name__}") from exc


if __name__ == "__main__":
    seed_all()

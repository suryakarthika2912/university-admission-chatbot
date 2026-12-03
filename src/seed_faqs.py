from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError

from app import create_app
from db import db, FAQ


SEED_FAQS = [
    {
        "category": "Admissions",
        "question": "How can I apply for admission at KGiSL Institute of Technology?",
        "answer": (
            "The prescribed application form can be obtained from the KGiSL Institute of Technology "
            "Administrative Office by paying Rs. 500/- in person or by Bank Demand Draft drawn in "
            "favour of KGiSL Institute of Technology, Coimbatore - 641 035.\n"
            "Filled-in application forms must be submitted along with photocopies of all qualifying "
            "examination certificates.\n\n"
            "For current admission cycle availability, Government Quota (TNEA / TANCA) counselling, "
            "or Management Quota enquiries, please contact the Admissions Office at "
            "+91-9095244488, +91-9095222222, 0422-4419999 (Extn: 9942), or admission@kgkite.ac.in.\n\n"
            "Source: https://www.kgkite.ac.in/admission/"
        ),
    },
    {
        "category": "Contact",
        "question": "What are the admission contact numbers and email for KGiSL Institute of Technology?",
        "answer": (
            "You can reach the KGiSL Institute of Technology Admissions Office through:\n"
            "- Admission Enquiry Numbers: +91-9095244488, +91-9095222222\n"
            "- College Landline: 0422-4419999 (Extn: 9942)\n"
            "- Admission Email: admission@kgkite.ac.in\n"
            "- General Email: info@kgkite.ac.in\n\n"
            "Source: https://www.kgkite.ac.in/contact-us/"
        ),
    },
    {
        "category": "Contact",
        "question": "What is the college address and campus location of KGiSL Institute of Technology?",
        "answer": (
            "KGiSL Institute of Technology is located at:\n"
            "KGiSL Campus, 365, Thudiyalur Road,\n"
            "Saravanampatti, Coimbatore - 641035,\n"
            "Tamil Nadu, India.\n\n"
            "Source: https://www.kgkite.ac.in/contact-us/"
        ),
    },
    {
        "category": "Admissions",
        "question": "What documents are required for first-year UG (B.E. / B.Tech) admission?",
        "answer": (
            "Candidates seeking admission to First Year B.E. / B.Tech courses are required to submit "
            "the following certificates:\n"
            "1. Statement of marks of the qualifying examinations (original and 3 photocopies)\n"
            "2. Transfer Certificate (original and 3 photocopies)\n"
            "3. Conduct Certificate (original and 3 attested photocopies)\n"
            "4. Community Certificate (original and 3 attested photocopies, if applicable)\n"
            "5. Migration Certificate (original and 3 attested photocopies for candidates who passed "
            "other than HSC of Tamil Nadu)\n"
            "6. Passport-size photographs (6 Nos.)\n\n"
            "Please confirm any additional current-cycle requirements with the Admissions Office "
            "(+91-9095244488 / admission@kgkite.ac.in).\n\n"
            "Source: https://www.kgkite.ac.in/admission/"
        ),
    },
    {
        "category": "Admissions",
        "question": "What documents are required for lateral-entry (Direct II Year) admission?",
        "answer": (
            "Candidates seeking admission to Lateral Entry (Direct II Year B.E. / B.Tech) courses "
            "are required to submit:\n"
            "1. Statement of marks of the qualifying examinations (original and 3 photocopies)\n"
            "2. Diploma Mark Statements (original and 3 attested photocopies - for Lateral Entry only)\n"
            "3. SSLC Mark Statement (original and 3 attested photocopies - for Lateral Entry only)\n"
            "4. Transfer Certificate (original and 3 photocopies)\n"
            "5. Conduct Certificate (original and 3 attested photocopies)\n"
            "6. Community Certificate (original and 3 attested photocopies, if applicable)\n"
            "7. Migration Certificate (original and 3 attested photocopies for candidates who passed "
            "other than HSC of Tamil Nadu)\n"
            "8. Passport-size photographs (6 Nos.)\n\n"
            "Source: https://www.kgkite.ac.in/admission/"
        ),
    },
    {
        "category": "Admissions",
        "question": "What documents are required for M.E. postgraduate admission?",
        "answer": (
            "Candidates seeking admission to M.E. degree courses are required to submit:\n"
            "1. Transfer Certificate (original and 3 photocopies)\n"
            "2. Provisional / Degree Certificate (original and 3 attested photocopies)\n"
            "3. UG Mark Statements (original and 3 attested photocopies)\n"
            "4. TANCET / CET Score Card (original and 3 attested photocopies)\n"
            "5. Conduct Certificate (original and 3 attested photocopies)\n"
            "6. Community Certificate (original and 3 attested photocopies)\n"
            "7. Migration Certificate (original and 3 attested photocopies for candidates who passed "
            "HSC / +2 or qualifying exams outside Tamil Nadu State)\n"
            "8. Passport-size photographs (6 Nos.)\n\n"
            "Source: https://www.kgkite.ac.in/admission/"
        ),
    },
    {
        "category": "Eligibility",
        "question": "What is the community-wise admission eligibility for First Year B.E. / B.Tech?",
        "answer": (
            "Published community-wise eligibility for First Year B.E. / B.Tech (pass in 12th standard "
            "or equivalent with Mathematics, Physics, and Chemistry):\n"
            "- Other Communities (OC): At least 50% aggregate marks in Mathematics, Physics & Chemistry.\n"
            "- Backward Class (BC): At least 45% aggregate marks in Mathematics, Physics & Chemistry "
            "(Community Certificate signed by the Tahsildar required).\n"
            "- Most Backward Class (MBC): At least 40% aggregate marks in Mathematics, Physics & Chemistry "
            "(Community Certificate signed by the Tahsildar required).\n"
            "- SC / SCA / ST Candidates: At least 40% aggregate marks in Mathematics, Physics & Chemistry "
            "(Community Certificate signed by the Tahsildar required).\n"
            "Note: Candidates from other states, irrespective of their community, are considered under OC.\n\n"
            "Source: https://www.kgkite.ac.in/admission/"
        ),
    },
    {
        "category": "Eligibility",
        "question": "What is the lateral-entry eligibility for Direct Second Year B.E. / B.Tech?",
        "answer": (
            "Published community-wise eligibility for Lateral Entry (Direct II Year B.E. / B.Tech):\n"
            "- Other Communities (OC): Pass in a 3-year Diploma examination conducted by the State Board "
            "of Technical Education in relevant subjects, or a recognized B.Sc. degree of minimum 3 years "
            "duration with Mathematics as a subject (the official admission page specifies 55% minimum marks).\n"
            "- Backward Class (BC): Aggregate of 50% marks in the final-year Diploma / final-year B.Sc. degree.\n"
            "- Most Backward Class (MBC): Aggregate of 45% marks in the final-year Diploma / final-year B.Sc. degree.\n"
            "- SC / SCA / ST Candidates: Aggregate of 40% marks in the Diploma / B.Sc. degree course.\n"
            "Note: B.Sc. candidates must have studied Mathematics at +2 level or as a core/ancillary subject at B.Sc. level.\n\n"
            "Source: https://www.kgkite.ac.in/admission/"
        ),
    },
    {
        "category": "Scholarships",
        "question": "What scholarships are available at KGiSL Institute of Technology?",
        "answer": (
            "KGiSL Institute of Technology lists institutional and government scholarship categories:\n"
            "1. Institution Scholarships:\n"
            "   - Full College Fee Waiver, 50% College Fee Waiver, and 10% College Fee Waiver for Meritorious Students\n"
            "   - Single Parent Scholarships\n"
            "   - Differently-abled Students Scholarships\n"
            "   - Sports Quota Scholarships (100% fee waiver)\n"
            "2. K-SAT (KGiSL Scholarship and Assessment Test): Up to 80% scholarship based on K-SAT and board results.\n"
            "3. Government Scholarships (listed for AY 2025-26 on the Student Welfare page): First Graduate, "
            "Post-Matric, and central/state schemes such as AICTE Pragati.\n\n"
            "For current academic-year eligibility and application status, please contact the Admissions Office "
            "(+91-9095244488 / admission@kgkite.ac.in).\n\n"
            "Sources:\n"
            "https://www.kgkite.ac.in/admission/\n"
            "https://www.kgkite.ac.in/scholarship/\n"
            "https://www.kgkite.ac.in/student-welfare/"
        ),
    },
    {
        "category": "Scholarships",
        "question": "What is the K-SAT scholarship examination?",
        "answer": (
            "K-SAT (KGiSL Scholarship and Assessment Test) is KGiSL Institute of Technology's "
            "scholarship and assessment test offering up to 80% scholarship.\n"
            "- Published Exam Cycle: The official scholarship page describes K-SAT-2026 (for 2026 admission) "
            "conducted via Computer-Based Test (CBT) in 2 rounds (Round 1 is a 90-minute MCQ test).\n"
            "- Published Engineering Eligibility (2026 admission cycle): Minimum 60% aggregate in Maths, "
            "Physics, and Chemistry.\n"
            "- Registration Status: The official portal currently displays 'Registration Closed'.\n\n"
            "Please do not assume registration is open; contact the official Admissions Office at "
            "+91-9095244488, +91-9095222222, or admission@kgkite.ac.in for any upcoming schedule.\n\n"
            "Source: https://www.kgkite.ac.in/scholarship/"
        ),
    },
    {
        "category": "Hostel",
        "question": "What hostel facilities are available at KGiSL Institute of Technology?",
        "answer": (
            "Verified hostel details from official KGiSL Institute of Technology publications:\n"
            "- The official scholarship portal notes safe and comfortable hostel accommodation for students.\n"
            "- The 2025-26 Mandatory Disclosure records an on-campus Boys Hostel with 20 rooms (40 capacity) "
            "and 54 rooms (216 capacity).\n"
            "- Detailed hostel fee structures and current girls' hostel room availability are not listed in "
            "those published summaries.\n\n"
            "For current hostel availability, girls' hostel details, and applicable hostel fees, please "
            "contact the Admissions Office (+91-9095244488, +91-9095222222, admission@kgkite.ac.in).\n\n"
            "Sources:\n"
            "https://www.kgkite.ac.in/scholarship/\n"
            "https://www.kgkite.ac.in/student-welfare/\n"
            "https://www.kgkite.ac.in/wp-content/uploads/2026/02/Mandatory-Disclosure-2025-26-1.pdf"
        ),
    },
    {
        "category": "Fees",
        "question": "What is the fee structure at KGiSL Institute of Technology?",
        "answer": (
            "The published Mandatory Disclosure for the 2025-26 academic year lists the following UG fee structure:\n"
            "- First Year Total: Rs. 1,51,000\n"
            "  (Tuition Fee: Rs. 50,000; Placement Training & Skill Enhancement Fee: Rs. 75,000; "
            "Insurance & Other Contingencies Fee: Rs. 1,000; One-time Non-Refundable Admission Fee: Rs. 25,000)\n"
            "- Second Year Onwards Total: Rs. 96,000\n"
            "  (Tuition Fee: Rs. 50,000; Placement Training & Skill Enhancement Fee: Rs. 45,000; "
            "Insurance & Other Contingencies Fee: Rs. 1,000)\n"
            "- One-time Anna University Registration & Recognition Fee (2025-26 disclosure): Rs. 2,200\n\n"
            "Important Clarification: These figures are from the published 2025-26 Mandatory Disclosure and "
            "are NOT confirmed current 2026-27 fees. Please contact the official Admissions Office at "
            "+91-9095244488, +91-9095222222, or admission@kgkite.ac.in to confirm current academic-year fees.\n\n"
            "Source: https://www.kgkite.ac.in/wp-content/uploads/2026/02/Mandatory-Disclosure-2025-26-1.pdf"
        ),
    },
]


def seed_faqs():
    """
    Idempotently insert verified KGiSL admission FAQs into PostgreSQL.
    Running multiple times will not create duplicate records.
    """
    app = create_app()

    with app.app_context():
        db.create_all()

        inserted_count = 0
        skipped_count = 0

        try:
            for item in SEED_FAQS:
                question = item["question"].strip()
                answer = item["answer"].strip()
                category = item.get("category")

                existing = FAQ.query.filter(
                    func.lower(FAQ.question) == question.lower()
                ).first()

                if existing:
                    skipped_count += 1
                    continue

                faq = FAQ(
                    question=question,
                    answer=answer,
                    category=category,
                )
                db.session.add(faq)
                inserted_count += 1

            db.session.commit()
            total_count = FAQ.query.count()

            print(
                f"FAQ seed complete: {inserted_count} inserted, "
                f"{skipped_count} skipped (already existed). "
                f"Total FAQs in database: {total_count}."
            )

        except SQLAlchemyError as exc:
            db.session.rollback()
            raise RuntimeError(f"Database error while seeding FAQs: {exc}") from exc


if __name__ == "__main__":
    seed_faqs()

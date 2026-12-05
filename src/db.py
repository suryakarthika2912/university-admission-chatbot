
from datetime import datetime, timezone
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


# Conversation session model
class Conversation(db.Model):
    __tablename__ = "conversations"

    # Unique ID for each conversation
    conversation_id = db.Column(db.Integer, primary_key=True)

    # SHA-256 hash of the unpredictable browser session identifier
    session_token_hash = db.Column(db.String(64), nullable=False, index=True)

    # Whether this conversation is the active thread for the session
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    # Timestamps
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # Ordered messages belonging to this conversation
    messages = db.relationship(
        "ChatMessage",
        back_populates="conversation",
        order_by="ChatMessage.message_id.asc()",
        cascade="all, delete-orphan",
    )


# Individual chat turn message model
class ChatMessage(db.Model):
    __tablename__ = "chat_messages"

    # Unique ID for each stored message
    message_id = db.Column(db.Integer, primary_key=True)

    # Parent conversation foreign key
    conversation_id = db.Column(
        db.Integer,
        db.ForeignKey("conversations.conversation_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Sender role: 'user' or 'assistant'
    role = db.Column(db.String(20), nullable=False)

    # Message text (never store secrets or credentials)
    content = db.Column(db.Text, nullable=False)

    # Creation timestamp
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    # Parent conversation relationship
    conversation = db.relationship("Conversation", back_populates="messages")



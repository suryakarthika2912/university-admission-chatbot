import hashlib
import logging
import secrets
from datetime import datetime, timezone

from flask import session
from sqlalchemy.exc import SQLAlchemyError

from db import ChatMessage, Conversation, db

logger = logging.getLogger(__name__)
MAX_CONTEXT_MESSAGES = 8


def _hash_session_token(raw_token):
    """
    Hash the session identifier with SHA-256 so raw tokens are never stored in PostgreSQL.
    """
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def get_or_create_chat_session_token():
    """
    Retrieve or securely generate an unpredictable session identifier for the browser session.
    """
    token = session.get("chat_session_id")
    if not isinstance(token, str) or len(token) < 16:
        token = secrets.token_urlsafe(32)
        session["chat_session_id"] = token
        session.permanent = True
    return token


def get_active_conversation(create=False):
    """
    Retrieve the active Conversation owned by the current browser session.
    Returns None on empty state (when create=False) or raises SQLAlchemyError on DB issues.
    """
    token = get_or_create_chat_session_token()
    token_hash = _hash_session_token(token)

    active_id = session.get("active_conversation_id")
    conv = None

    if isinstance(active_id, int):
        conv = Conversation.query.filter_by(
            conversation_id=active_id,
            session_token_hash=token_hash,
            is_active=True,
        ).first()

    if conv is None:
        conv = (
            Conversation.query.filter_by(
                session_token_hash=token_hash,
                is_active=True,
            )
            .order_by(Conversation.conversation_id.desc())
            .first()
        )

    if conv is None and create:
        conv = Conversation(
            session_token_hash=token_hash,
            is_active=True,
        )
        db.session.add(conv)
        db.session.commit()

    if conv is not None:
        session["active_conversation_id"] = conv.conversation_id

    return conv


def get_recent_messages(conversation, limit=MAX_CONTEXT_MESSAGES):
    """
    Return the latest bounded message history (up to `limit` messages) for an active
    conversation owned by the current session, ordered chronologically.
    """
    if conversation is None or not conversation.is_active:
        return []

    token = get_or_create_chat_session_token()
    token_hash = _hash_session_token(token)
    if conversation.session_token_hash != token_hash:
        return []

    rows = (
        ChatMessage.query.filter_by(conversation_id=conversation.conversation_id)
        .order_by(ChatMessage.message_id.desc())
        .limit(limit)
        .all()
    )
    rows.reverse()

    return [
        {"role": msg.role, "content": msg.content}
        for msg in rows
    ]


def get_conversation_history_for_client(limit=50):
    """
    Retrieve active conversation messages for restoring UI state after page refresh.
    Never exposes internal session identifiers.
    """
    try:
        conv = get_active_conversation(create=False)
        if conv is None:
            return [], False
        messages = get_recent_messages(conv, limit=limit)
        return messages, False
    except SQLAlchemyError as exc:
        logger.error("Failed to retrieve conversation history: %s", type(exc).__name__)
        return [], True


def save_chat_turn(conversation, user_message, bot_response):
    """
    Persist a user question and assistant reply to PostgreSQL for the active conversation.
    """
    if conversation is None:
        return False

    try:
        now = datetime.now(timezone.utc)
        user_msg = ChatMessage(
            conversation_id=conversation.conversation_id,
            role="user",
            content=user_message,
            created_at=now,
        )
        assistant_msg = ChatMessage(
            conversation_id=conversation.conversation_id,
            role="assistant",
            content=bot_response,
            created_at=now,
        )
        conversation.updated_at = now
        db.session.add_all([user_msg, assistant_msg])
        db.session.commit()
        return True
    except SQLAlchemyError as exc:
        db.session.rollback()
        logger.error("Failed to save chat turn: %s", type(exc).__name__)
        return False


def reset_active_conversation():
    """
    Deactivate the current session's active conversation(s) and create a fresh one
    so prior context is no longer used.
    """
    token = get_or_create_chat_session_token()
    token_hash = _hash_session_token(token)

    try:
        active_convs = Conversation.query.filter_by(
            session_token_hash=token_hash,
            is_active=True,
        ).all()
        for conv in active_convs:
            conv.is_active = False

        new_conv = Conversation(
            session_token_hash=token_hash,
            is_active=True,
        )
        db.session.add(new_conv)
        db.session.commit()
        session["active_conversation_id"] = new_conv.conversation_id
        return new_conv, False
    except SQLAlchemyError as exc:
        db.session.rollback()
        logger.error("Failed to reset active conversation: %s", type(exc).__name__)
        return None, True

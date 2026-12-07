import logging
import os
import sys

from flask_migrate import upgrade as alembic_upgrade
from sqlalchemy import text

# Ensure src/ is on sys.path when invoked from the project root
base_dir = os.path.dirname(os.path.abspath(__file__))
if base_dir not in sys.path:
    sys.path.insert(0, base_dir)

from app import create_app  # noqa: E402
from db import db  # noqa: E402
from seed_data import seed_database_if_empty  # noqa: E402

logger = logging.getLogger(__name__)

POSTGRES_BOOTSTRAP_LOCK_ID = 84729101


def _run_migrations_and_seed(migrations_dir):
    """
    Run Alembic migrations explicitly and populate initial seed data only after
    migrations succeed. Never falls back to db.create_all().
    """
    if not os.path.isdir(migrations_dir):
        raise FileNotFoundError(
            f"Alembic migrations directory not found: {migrations_dir}"
        )

    alembic_upgrade(directory=migrations_dir)
    seed_database_if_empty()


def bootstrap_production_database(flask_app):
    """
    Explicitly apply Alembic migrations and seed empty knowledge-base tables
    during WSGI worker startup, using a PostgreSQL advisory lock so concurrent
    workers cannot migrate or seed simultaneously. Fails startup on error.
    """
    if os.getenv("SKIP_DB_BOOTSTRAP", "0") == "1":
        return

    migrations_dir = os.path.join(os.path.dirname(base_dir), "migrations")

    with flask_app.app_context():
        try:
            dialect = db.engine.dialect.name
            if dialect == "postgresql":
                with db.engine.connect().execution_options(
                    isolation_level="AUTOCOMMIT"
                ) as lock_conn:
                    lock_conn.execute(
                        text("SELECT pg_advisory_lock(:lock_id)"),
                        {"lock_id": POSTGRES_BOOTSTRAP_LOCK_ID},
                    )
                    try:
                        _run_migrations_and_seed(migrations_dir)
                    finally:
                        lock_conn.execute(
                            text("SELECT pg_advisory_unlock(:lock_id)"),
                            {"lock_id": POSTGRES_BOOTSTRAP_LOCK_ID},
                        )
            else:
                _run_migrations_and_seed(migrations_dir)
        except Exception as exc:
            logger.error(
                "WSGI database migration/bootstrap failed (%s). Failing startup.",
                type(exc).__name__,
            )
            raise


# Production WSGI application instance (imported per Gunicorn worker; do not use --preload)
app = create_app()
bootstrap_production_database(app)

"""Ensure core courses, eligibility, and faqs tables exist

Revision ID: 2b4f8c9a1d02
Revises: 76c02c2110c0
Create Date: 2026-12-05 21:25:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '2b4f8c9a1d02'
down_revision = '76c02c2110c0'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if 'courses' not in existing_tables:
        op.create_table(
            'courses',
            sa.Column('course_id', sa.Integer(), nullable=False),
            sa.Column('course_name', sa.String(length=150), nullable=False),
            sa.Column('duration', sa.String(length=50), nullable=False),
            sa.Column('description', sa.Text(), nullable=True),
            sa.Column('program_level', sa.String(length=50), nullable=True),
            sa.PrimaryKeyConstraint('course_id'),
        )

    if 'eligibility' not in existing_tables:
        op.create_table(
            'eligibility',
            sa.Column('eligibility_id', sa.Integer(), nullable=False),
            sa.Column('program_level', sa.String(length=50), nullable=False),
            sa.Column('admission_type', sa.String(length=100), nullable=False),
            sa.Column('community', sa.String(length=100), nullable=False),
            sa.Column('criteria', sa.Text(), nullable=False),
            sa.Column('source_url', sa.String(length=500), nullable=True),
            sa.PrimaryKeyConstraint('eligibility_id'),
        )

    if 'faqs' not in existing_tables:
        op.create_table(
            'faqs',
            sa.Column('faq_id', sa.Integer(), nullable=False),
            sa.Column('question', sa.String(length=500), nullable=False),
            sa.Column('answer', sa.Text(), nullable=False),
            sa.Column('category', sa.String(length=100), nullable=True),
            sa.PrimaryKeyConstraint('faq_id'),
        )


def downgrade():
    # Intentionally preserve core knowledge-base tables on downgrade to prevent data loss
    pass

"""Add review scheduling, searchable Card metadata, and relation notes.

Revision ID: 0002_review_search_relation_notes
Revises: 0001_phase2_core
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0002_review_search_relation_notes"
down_revision: Union[str, None] = "0001_phase2_core"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("expressions", sa.Column("review_status", sa.String(length=24), server_default="new", nullable=False))
    op.add_column("expressions", sa.Column("next_review_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("expressions", sa.Column("last_reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("expressions", sa.Column("review_count", sa.Integer(), server_default="0", nullable=False))
    op.create_index("ix_expression_user_review", "expressions", ["user_id", "next_review_at"])
    op.create_index("ix_expressions_next_review_at", "expressions", ["next_review_at"])
    op.add_column("relation_labels", sa.Column("note", sa.Text(), server_default="", nullable=False))


def downgrade() -> None:
    op.drop_column("relation_labels", "note")
    op.drop_index("ix_expressions_next_review_at", table_name="expressions")
    op.drop_index("ix_expression_user_review", table_name="expressions")
    op.drop_column("expressions", "review_count")
    op.drop_column("expressions", "last_reviewed_at")
    op.drop_column("expressions", "next_review_at")
    op.drop_column("expressions", "review_status")

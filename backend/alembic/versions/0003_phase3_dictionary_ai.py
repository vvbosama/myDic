"""Persist dictionary snapshots and AI invocation/confirmation state.

Revision ID: 0003_phase3_dictionary_ai
Revises: 0002_review_search_relation_notes
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0003_phase3_dictionary_ai"
down_revision: Union[str, None] = "0002_review_search_relation_notes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("expressions", sa.Column("dictionary_source", sa.String(length=120), nullable=True))
    op.add_column("expressions", sa.Column("dictionary_queried_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("expressions", sa.Column("dictionary_payload", postgresql.JSONB(), nullable=True))
    op.create_table(
        "ai_invocations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("request_id", sa.String(length=128), nullable=True),
        sa.Column("operation", sa.String(length=32), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("input_chars", sa.Integer(), server_default="0", nullable=False),
        sa.Column("output_chars", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ai_invocation_user_created", "ai_invocations", ["user_id", "created_at"])
    op.create_table(
        "ai_suggestions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("invocation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_expression_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("source_text", sa.String(length=255), nullable=False),
        sa.Column("expression", sa.String(length=255), nullable=False),
        sa.Column("normalized_expression", sa.String(length=255), nullable=False),
        sa.Column("target_expression_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("relation_type", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.Text(), server_default="", nullable=False),
        sa.Column("status", sa.String(length=24), server_default="pending", nullable=False),
        sa.Column("accepted_edge_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["invocation_id"], ["ai_invocations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_expression_id"], ["expressions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["target_expression_id"], ["expressions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["accepted_edge_id"], ["relation_edges.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ai_suggestion_user_status", "ai_suggestions", ["user_id", "status"])


def downgrade() -> None:
    op.drop_index("ix_ai_suggestion_user_status", table_name="ai_suggestions")
    op.drop_table("ai_suggestions")
    op.drop_index("ix_ai_invocation_user_created", table_name="ai_invocations")
    op.drop_table("ai_invocations")
    op.drop_column("expressions", "dictionary_payload")
    op.drop_column("expressions", "dictionary_queried_at")
    op.drop_column("expressions", "dictionary_source")

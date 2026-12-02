"""interviews

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "interviews",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("resume_id", sa.Uuid(), nullable=True),
        sa.Column("job_description_id", sa.Uuid(), nullable=True),
        sa.Column("focus", sa.String(length=20), nullable=False),
        sa.Column("question_count", sa.SmallInteger(), nullable=False),
        sa.Column("candidate", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("plan", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "status",
            sa.String(length=30),
            server_default="ready_for_question",
            nullable=False,
        ),
        sa.Column(
            "current_number", sa.SmallInteger(), server_default="0", nullable=False
        ),
        sa.Column("summary", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("overall_score", sa.Float(), nullable=True),
        sa.Column("lease_id", sa.Uuid(), nullable=True),
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('ready_for_question', 'awaiting_answer', 'ready_for_summary',"
            " 'completed')",
            name=op.f("ck_interviews_status"),
        ),
        sa.CheckConstraint(
            "focus IN ('mixed', 'behavioral', 'role_specific')",
            name=op.f("ck_interviews_focus"),
        ),
        sa.CheckConstraint(
            "question_count BETWEEN 3 AND 10", name=op.f("ck_interviews_question_count")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_interviews_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["resume_id"],
            ["documents.id"],
            name=op.f("fk_interviews_resume_id_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["job_description_id"],
            ["documents.id"],
            name=op.f("fk_interviews_job_description_id_documents"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_interviews")),
    )
    op.create_index("ix_interviews_user_id_id", "interviews", ["user_id", "id"])
    # Deleting a document sets these to NULL; the indexes keep that from scanning the table.
    op.create_index(op.f("ix_interviews_resume_id"), "interviews", ["resume_id"])
    op.create_index(
        op.f("ix_interviews_job_description_id"), "interviews", ["job_description_id"]
    )


def downgrade() -> None:
    op.drop_table("interviews")

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ai_agent.db.base import Base


class Interview(Base):
    """
    One mock interview. `status` is the state machine the server owns:

        ready_for_question ──ask──▶ awaiting_answer ──answer + evaluate──▶ ready_for_question
                                                     └──(last answer)──▶ ready_for_summary ──▶ completed

    While a step runs, `lease_id`/`lease_until` are set: other requests get 409, and every
    write checks lease_id (a fencing token), so a step whose lease ran out can't save.

    Queries:
    - list a user's interviews, newest first (each list view): index (user_id, id).
    - get one by id for its owner (every step): primary key.
    - deleting a document sets its interviews' reference to NULL: indexes on both document ids.
    """

    __tablename__ = "interviews"
    __table_args__ = (
        CheckConstraint(
            "status IN ('ready_for_question', 'awaiting_answer', 'ready_for_summary',"
            " 'completed')",
            name="status",
        ),
        CheckConstraint(
            "focus IN ('mixed', 'behavioral', 'role_specific')", name="focus"
        ),
        CheckConstraint("question_count BETWEEN 3 AND 10", name="question_count"),
        Index("ix_interviews_user_id_id", "user_id", "id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.uuidv7())
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # SET NULL: deleting a document keeps the interview (its plan and transcript stay readable).
    resume_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), index=True
    )
    job_description_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), index=True
    )
    focus: Mapped[str] = mapped_column(String(20))
    question_count: Mapped[int] = mapped_column(SmallInteger)
    # A copy of the profile when the interview was created: {"target_role": ..., ...}
    candidate: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # InterviewPlan, once made.
    plan: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

    status: Mapped[str] = mapped_column(String(30), server_default="ready_for_question")
    # How many questions have been asked so far.
    current_number: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    summary: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # InterviewSummary
    # The mean of the turn scores, computed by us, not the model.
    overall_score: Mapped[float | None] = mapped_column(Float)

    lease_id: Mapped[UUID | None]
    lease_until: Mapped[datetime | None]

    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    completed_at: Mapped[datetime | None]


class InterviewTurn(Base):
    """
    One question and its answer. Query: all turns of an interview in order (every step):
    the unique index (interview_id, number).
    """

    __tablename__ = "interview_turns"
    __table_args__ = (UniqueConstraint("interview_id", "number"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.uuidv7())
    interview_id: Mapped[UUID] = mapped_column(
        ForeignKey("interviews.id", ondelete="CASCADE")
    )
    number: Mapped[int] = mapped_column(SmallInteger)  # 1, 2, 3...
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str | None] = mapped_column(Text)
    evaluation: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # Evaluation
    # 1-5, copied out of `evaluation` so averages are simple SQL.
    score: Mapped[int | None] = mapped_column(SmallInteger)
    asked_at: Mapped[datetime] = mapped_column(server_default=func.now())
    answered_at: Mapped[datetime | None]

from datetime import datetime
from uuid import UUID

from sqlalchemy import ForeignKey, SmallInteger, String, func
from sqlalchemy.orm import Mapped, mapped_column

from ai_agent.db.base import Base


class Profile(Base):
    """
    What the interviewer needs to know about the candidate, beyond the resume.
    One per user, so user_id is the primary key. Query: by user_id on every read and save.
    """

    __tablename__ = "profiles"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    full_name: Mapped[str] = mapped_column(String(100))
    target_role: Mapped[str] = mapped_column(String(100))  # "Product Marketing Manager"
    industry: Mapped[str | None] = mapped_column(String(100))  # "B2B SaaS"
    years_experience: Mapped[int | None] = mapped_column(SmallInteger)
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())

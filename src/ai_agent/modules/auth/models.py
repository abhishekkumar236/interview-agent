from datetime import datetime
from uuid import UUID

from sqlalchemy import ForeignKey, LargeBinary, String, func
from sqlalchemy.orm import Mapped, mapped_column

from ai_agent.db.base import Base


class User(Base):
    """
    Queries: find by email on every login (unique index on email);
    find by id on GET /v1/me (primary key).
    """

    __tablename__ = "users"

    # uuidv7() (Postgres 18): ids sort by creation time, so inserts append to the index.
    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.uuidv7())
    email: Mapped[str] = mapped_column(String(254), unique=True)  # stored lower-case
    # argon2id hash, never the password itself.
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class RefreshToken(Base):
    """
    One row per refresh token ever issued. Every token from one login shares a `family_id`.
    Queries: use a token by hash on every refresh (unique index on token_hash);
    revoke a family on logout or reuse (index on family_id);
    delete with the user (index on user_id, needed by the cascading foreign key).
    """

    __tablename__ = "refresh_tokens"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.uuidv7())
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    family_id: Mapped[UUID] = mapped_column(index=True)
    # SHA-256 of the token. A database leak alone doesn't let anyone sign in.
    token_hash: Mapped[bytes] = mapped_column(LargeBinary(32), unique=True)
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]  # set when used, logged out or revoked
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

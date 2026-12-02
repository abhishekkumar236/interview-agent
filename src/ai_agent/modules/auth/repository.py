from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ai_agent.modules.auth.models import RefreshToken, User


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, email: str, password_hash: str) -> User | None:
        """
        Returns None when the email is taken. The unique index decides, not a lookup first,
        so two sign-ups with the same email at the same moment can't both succeed.
        """
        statement = (
            insert(User)
            .values(email=email, password_hash=password_hash)
            .on_conflict_do_nothing(index_elements=[User.email])
            .returning(User)
        )
        return (await self._session.scalars(statement)).one_or_none()

    async def get_by_email(self, email: str) -> User | None:
        return await self._session.scalar(select(User).where(User.email == email))

    async def get(self, user_id: UUID) -> User | None:
        return await self._session.get(User, user_id)

    async def delete(self, user_id: UUID) -> None:
        """Every row that references the user goes too (ON DELETE CASCADE)."""
        await self._session.execute(delete(User).where(User.id == user_id))


class RefreshTokenRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(
        self, user_id: UUID, family_id: UUID, token_hash: bytes, expires_at: datetime
    ) -> None:
        self._session.add(
            RefreshToken(
                user_id=user_id,
                family_id=family_id,
                token_hash=token_hash,
                expires_at=expires_at,
            )
        )

    async def use(self, token_hash: bytes, now: datetime) -> RefreshToken | None:
        """
        Marks a live token as used and returns it; None if it is unknown, already used,
        revoked or expired. A single conditional UPDATE: of two refreshes with the same
        token at the same moment, only one gets the row back.
        """
        statement = (
            update(RefreshToken)
            .where(
                RefreshToken.token_hash == token_hash,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > now,
            )
            .values(revoked_at=now)
            .returning(RefreshToken)
        )
        return (await self._session.scalars(statement)).one_or_none()

    async def get_by_hash(self, token_hash: bytes) -> RefreshToken | None:
        return await self._session.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        )

    async def revoke_family(self, family_id: UUID, now: datetime) -> None:
        await self._session.execute(
            update(RefreshToken)
            .where(
                RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None)
            )
            .values(revoked_at=now)
        )

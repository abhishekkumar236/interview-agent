from uuid import UUID

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ai_agent.modules.profiles.models import Profile
from ai_agent.modules.profiles.schemas import ProfileRequest


class ProfileRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, user_id: UUID) -> Profile | None:
        return await self._session.get(Profile, user_id)

    async def upsert(self, user_id: UUID, data: ProfileRequest) -> Profile:
        """Insert, or replace if the user already has one. One statement, so no race."""
        fields = data.model_dump()
        statement = (
            insert(Profile)
            .values(user_id=user_id, **fields)
            .on_conflict_do_update(
                index_elements=[Profile.user_id],
                set_={**fields, "updated_at": func.now()},
            )
            .returning(Profile)
        )
        return (await self._session.scalars(statement)).one()

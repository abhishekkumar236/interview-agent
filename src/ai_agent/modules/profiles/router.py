from typing import Annotated

from fastapi import APIRouter, Depends

from ai_agent.api.dependencies import SessionDep
from ai_agent.modules.auth import CurrentUserId
from ai_agent.modules.profiles.repository import ProfileRepository
from ai_agent.modules.profiles.schemas import ProfileRequest, ProfileResponse
from ai_agent.modules.profiles.service import ProfileService

router = APIRouter(prefix="/v1", tags=["profile"])


def get_profile_service(session: SessionDep) -> ProfileService:
    return ProfileService(session, ProfileRepository(session))


ProfileServiceDep = Annotated[ProfileService, Depends(get_profile_service)]


# No id in the path: a user can only ever reach their own profile.
@router.get("/profile")
async def get_profile(
    user_id: CurrentUserId, profiles: ProfileServiceDep
) -> ProfileResponse:
    return ProfileResponse.model_validate(await profiles.get(user_id))


@router.put("/profile")
async def put_profile(
    body: ProfileRequest, user_id: CurrentUserId, profiles: ProfileServiceDep
) -> ProfileResponse:
    return ProfileResponse.model_validate(await profiles.save(user_id, body))

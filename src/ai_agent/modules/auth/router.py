from fastapi import APIRouter, Depends, Response

from ai_agent.modules.auth.dependencies import (
    AuthServiceDep,
    CurrentUserId,
    limit_auth_by_ip,
)
from ai_agent.modules.auth.schemas import (
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    TokenPair,
    UserResponse,
)

router = APIRouter(prefix="/v1", tags=["auth"])
sign_in = APIRouter(prefix="/auth", dependencies=[Depends(limit_auth_by_ip)])


@sign_in.post("/register", status_code=201)
async def register(body: RegisterRequest, auth: AuthServiceDep) -> UserResponse:
    user = await auth.register(body.email, body.password)
    return UserResponse.model_validate(user)


@sign_in.post("/login")
async def login(body: LoginRequest, auth: AuthServiceDep) -> TokenPair:
    return await auth.login(body.email, body.password)


@sign_in.post("/refresh")
async def refresh(body: RefreshRequest, auth: AuthServiceDep) -> TokenPair:
    """Swaps a refresh token for a new pair. Each refresh token works once."""
    return await auth.refresh(body.refresh_token)


@sign_in.post("/logout", status_code=204)
async def logout(body: RefreshRequest, auth: AuthServiceDep) -> Response:
    await auth.logout(body.refresh_token)
    return Response(status_code=204)


@router.get("/me")
async def me(user_id: CurrentUserId, auth: AuthServiceDep) -> UserResponse:
    return UserResponse.model_validate(await auth.get_user(user_id))


router.include_router(sign_in)

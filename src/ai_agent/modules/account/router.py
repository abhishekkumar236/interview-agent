from fastapi import APIRouter, Response
from pydantic import BaseModel, Field

from ai_agent.modules.account.service import AccountService
from ai_agent.modules.auth import AuthServiceDep, CurrentUserId
from ai_agent.modules.documents import DocumentServiceDep

router = APIRouter(prefix="/v1", tags=["account"])


class DeleteAccountRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)


@router.delete("/me", status_code=204)
async def delete_account(
    body: DeleteAccountRequest,
    user_id: CurrentUserId,
    auth: AuthServiceDep,
    documents: DocumentServiceDep,
) -> Response:
    """Erases the account and everything in it: profile, sessions, documents and files."""
    await AccountService(auth, documents).delete_account(user_id, body.password)
    return Response(status_code=204)

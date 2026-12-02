from uuid import UUID

from ai_agent.modules.auth.service import AuthService
from ai_agent.modules.documents.service import DocumentService


class AccountService:
    """Actions that span modules. Each module still deletes its own data."""

    def __init__(self, auth: AuthService, documents: DocumentService) -> None:
        self._auth = auth
        self._documents = documents

    async def delete_account(self, user_id: UUID, password: str) -> None:
        """
        1. Check the password.
        2. Delete the user's files.
        3. Delete the user row; profile, sessions, documents and chunks go with it (cascade).
        Files go first: if step 3 fails, the user can retry and nothing is left behind.
        """
        await self._auth.check_password(user_id, password)
        await self._documents.delete_all_files(user_id)
        await self._auth.delete_user(user_id)

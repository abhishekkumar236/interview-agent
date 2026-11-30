import asyncio

import argon2
from argon2.exceptions import VerifyMismatchError


class PasswordHasher:
    """
    argon2id with the library's defaults (RFC 9106 low-memory profile).
    Hashing is slow on purpose (tens of ms of CPU), so it runs in a worker thread:
    on the event loop it would freeze every other request while it runs.
    """

    def __init__(self) -> None:
        self._argon2 = argon2.PasswordHasher()
        self._dummy_hash = self._argon2.hash("timing-equaliser")

    async def hash(self, password: str) -> str:
        return await asyncio.to_thread(self._argon2.hash, password)

    async def verify(self, password_hash: str | None, password: str) -> bool:
        """
        password_hash is None when no account has that email. We still do the same work
        against a dummy hash, so the response time doesn't reveal which emails exist.
        """
        try:
            await asyncio.to_thread(
                self._argon2.verify, password_hash or self._dummy_hash, password
            )
        except VerifyMismatchError:
            return False
        return password_hash is not None

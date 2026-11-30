from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


class Database:
    """One connection pool per process. Each request borrows a session from it."""

    def __init__(self, url: str, pool_size: int, timeout_seconds: float) -> None:
        self._engine = create_async_engine(
            url,
            pool_size=pool_size,
            pool_pre_ping=True,  # replaces connections the server closed while idle
            pool_timeout=timeout_seconds,  # waiting for a free connection
            connect_args={
                "timeout": timeout_seconds,  # opening a connection
                "command_timeout": timeout_seconds,  # each query
            },
        )
        # expire_on_commit=False: objects stay readable after commit, without a reload.
        self._sessions = async_sessionmaker(self._engine, expire_on_commit=False)

    def session(self) -> AsyncSession:
        return self._sessions()

    async def ping(self) -> None:
        async with self._engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    async def dispose(self) -> None:
        await self._engine.dispose()

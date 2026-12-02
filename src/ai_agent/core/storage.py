import asyncio
import os
import re
import shutil
from abc import ABC, abstractmethod
from pathlib import Path

# Keys are made by our code, never by users: "documents/<user id>/<document id>"
_VALID_KEY = re.compile(r"^[A-Za-z0-9_-]+(/[A-Za-z0-9_-]+)*$")


class FileStorage(ABC):
    """Where uploaded files live. Local disk now; an S3 adapter can replace it without other changes."""

    @abstractmethod
    async def save(self, key: str, data: bytes) -> None: ...

    @abstractmethod
    async def read(self, key: str) -> bytes:
        """Raises FileNotFoundError if there is no file under `key`."""

    @abstractmethod
    async def delete(self, key: str) -> None:
        """Deletes one file. No file there is fine, so it's safe to repeat."""

    @abstractmethod
    async def delete_prefix(self, prefix: str) -> None:
        """Deletes every file whose key starts with `prefix/`. Nothing there is fine."""


class LocalFileStorage(FileStorage):
    """Files under one root folder. Disk calls run in a worker thread to keep the event loop free."""

    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    async def save(self, key: str, data: bytes) -> None:
        await asyncio.to_thread(self._save, self._path(key), data)

    async def read(self, key: str) -> bytes:
        return await asyncio.to_thread(self._path(key).read_bytes)

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self._path(key).unlink, missing_ok=True)

    async def delete_prefix(self, prefix: str) -> None:
        await asyncio.to_thread(self._delete_folder, self._path(prefix))

    def _delete_folder(self, path: Path) -> None:
        if path.exists():
            shutil.rmtree(path)

    def _save(self, path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Write to a temporary file, then rename: a crash never leaves half a file.
        temporary = path.with_suffix(".tmp")
        temporary.write_bytes(data)
        os.replace(temporary, path)

    def _path(self, key: str) -> Path:
        if not _VALID_KEY.match(key):
            raise ValueError(f"invalid storage key: {key!r}")
        return self._root / key

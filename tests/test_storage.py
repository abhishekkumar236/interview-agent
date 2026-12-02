from pathlib import Path

import pytest

from ai_agent.core.storage import LocalFileStorage


async def test_save_read_and_overwrite(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path)

    await storage.save("documents/u1/d1", b"first")
    await storage.save("documents/u1/d1", b"second")

    assert await storage.read("documents/u1/d1") == b"second"
    assert not list(tmp_path.rglob("*.tmp"))  # the temporary file was renamed away


async def test_read_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        await LocalFileStorage(tmp_path).read("documents/u1/missing")


async def test_delete_is_safe_to_repeat(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path)
    await storage.save("documents/u1/d1", b"data")

    await storage.delete("documents/u1/d1")
    await storage.delete("documents/u1/d1")

    with pytest.raises(FileNotFoundError):
        await storage.read("documents/u1/d1")


async def test_delete_prefix_removes_only_that_users_files(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path)
    await storage.save("documents/u1/a", b"a")
    await storage.save("documents/u1/b", b"b")
    await storage.save("documents/u2/c", b"c")

    await storage.delete_prefix("documents/u1")
    await storage.delete_prefix("documents/u1")  # nothing left: still fine

    assert await storage.read("documents/u2/c") == b"c"
    assert not (tmp_path / "documents" / "u1").exists()


@pytest.mark.parametrize(
    "key", ["../outside", "/absolute", "documents/../../etc", "a b", "", "documents/"]
)
async def test_keys_cannot_escape_the_root(tmp_path: Path, key: str) -> None:
    with pytest.raises(ValueError):
        await LocalFileStorage(tmp_path).save(key, b"x")

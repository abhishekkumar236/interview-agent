from abc import ABC, abstractmethod


class Embedder(ABC):
    """Turns text into vectors; texts with similar meaning get vectors that point the same way."""

    @abstractmethod
    async def embed(self, texts: list[str]) -> list[list[float]]:
        """One vector per text, in the same order. ["led a team", "python"] -> [[0.01, ...], [...]]"""

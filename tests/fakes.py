import hashlib
import re

from ai_agent.llm.embeddings import Embedder
from ai_agent.modules.documents.models import EMBEDDING_DIMENSIONS


class FakeEmbedder(Embedder):
    """
    A deterministic stand-in for Gemini: each word adds 1 to one of 768 dimensions (chosen
    by hashing the word). Texts that share words point the same way, so search ranking can
    be tested without a network call.

    errors: raised one per call, in order, before calls start succeeding.
    """

    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self.errors: list[Exception] = []

    async def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(texts)
        if self.errors:
            raise self.errors.pop(0)
        return [self.vector(text) for text in texts]

    @staticmethod
    def vector(text: str) -> list[float]:
        vector = [0.0] * EMBEDDING_DIMENSIONS
        for word in re.findall(r"[a-z]+", text.lower()):
            index = (
                int(hashlib.md5(word.encode()).hexdigest(), 16) % EMBEDDING_DIMENSIONS
            )
            vector[index] += 1.0
        if not any(vector):  # cosine distance is undefined for an all-zero vector
            vector[0] = 1.0
        return vector

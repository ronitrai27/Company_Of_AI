"""Text to vectors. Memories store the model name, so vectors from different models are never compared."""

from __future__ import annotations

from typing import Protocol


class Embedder(Protocol):
    model: str
    floor: float  # similarity below this counts as unrelated; starting guesses, tune on real data

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class OpenAIEmbedder:
    def __init__(self, model: str = "text-embedding-3-small", floor: float = 0.25):
        from openai import OpenAI

        self.model, self.floor, self._client = model, floor, OpenAI(timeout=20)

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [d.embedding for d in self._client.embeddings.create(model=self.model, input=texts).data]


class LocalEmbedder:
    """Free and offline after the first download. Install with the `local` extra."""

    def __init__(self, model: str = "BAAI/bge-small-en-v1.5", floor: float = 0.55):
        from fastembed import TextEmbedding

        self.model, self.floor, self._model = model, floor, TextEmbedding(model)

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [v.tolist() for v in self._model.embed(texts)]

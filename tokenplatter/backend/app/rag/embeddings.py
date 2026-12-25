import asyncio
from typing import Protocol

from app.core.config import Settings


class EmbeddingProvider(Protocol):
    """Protocol for local embedding and reranking."""

    def count_tokens(self, text: str) -> int:
        ...

    async def embed_passages(self, texts: list[str]) -> list[list[float]]:
        ...

    async def embed_query(self, text: str) -> list[float]:
        ...

    async def rerank(self, query: str, documents: list[str]) -> list[float]:
        ...


class FastEmbedProvider:
    """Lazy-loaded FastEmbed + CrossEncoder provider executed off the request thread."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._embedder: object | None = None
        self._reranker: object | None = None

    def _get_embedder(self) -> object:
        if self._embedder is None:
            from fastembed import TextEmbedding

            self._embedder = TextEmbedding(model_name=self._settings.embedding_model)
        return self._embedder

    def _get_reranker(self) -> object:
        if self._reranker is None:
            from fastembed.rerank.cross_encoder import TextCrossEncoder

            self._reranker = TextCrossEncoder(model_name=self._settings.rerank_model)
        return self._reranker

    def count_tokens(self, text: str) -> int:
        try:
            embedder = self._get_embedder()
            tokenizer = getattr(getattr(embedder, "model", None), "tokenizer", None)
            if tokenizer is not None:
                encoded = tokenizer.encode(text)
                return len(encoded.ids)
        except Exception:
            pass
        return max(1, (len(text) + 2) // 3)

    async def embed_passages(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        def _run() -> list[list[float]]:
            embedder = self._get_embedder()
            vectors = list(embedder.passage_embed(texts))  # type: ignore[attr-defined]
            return [v.tolist() for v in vectors]

        return await asyncio.to_thread(_run)

    async def embed_query(self, text: str) -> list[float]:
        def _run() -> list[float]:
            embedder = self._get_embedder()
            vectors = list(embedder.query_embed([text]))  # type: ignore[attr-defined]
            return list(vectors[0].tolist())

        return await asyncio.to_thread(_run)

    async def rerank(self, query: str, documents: list[str]) -> list[float]:
        if not documents:
            return []

        def _run() -> list[float]:
            reranker = self._get_reranker()
            scores = list(reranker.rerank(query, documents))  # type: ignore[attr-defined]
            return [float(s) for s in scores]

        return await asyncio.to_thread(_run)

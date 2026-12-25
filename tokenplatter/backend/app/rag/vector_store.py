from dataclasses import dataclass
from typing import Any, Protocol

from app.core.config import Settings


@dataclass(frozen=True)
class VectorCandidate:
    """Candidate chunk returned from ChromaDB."""

    chunk_id: str
    text: str
    metadata: dict[str, Any]
    cosine_similarity: float


class VectorStore(Protocol):
    """Protocol for user-scoped vector storage."""

    def upsert_chunks(
        self,
        ids: list[str],
        embeddings: list[list[float]],
        documents: list[str],
        metadatas: list[dict[str, Any]],
    ) -> None:
        ...

    def query_candidates(
        self,
        user_id: str,
        query_embedding: list[float],
        n_results: int = 20,
        document_id: str | None = None,
    ) -> list[VectorCandidate]:
        ...

    def delete_document_vectors(
        self, user_id: str, document_id: str, index_version: int | None = None
    ) -> None:
        ...


class ChromaVectorStore:
    """ChromaDB HTTP client store keyed by chunk ID with user_id metadata filtering."""

    COLLECTION_NAME = "tokenplatter_chunks"

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._collection: Any = None

    def _get_collection(self) -> Any:
        if self._collection is None:
            import chromadb
            from chromadb.config import Settings as ChromaSettings

            client = chromadb.HttpClient(
                host=self._settings.chroma_host,
                port=self._settings.chroma_port,
                settings=ChromaSettings(anonymized_telemetry=False),
            )
            self._collection = client.get_or_create_collection(
                name=self.COLLECTION_NAME,
                metadata={"hnsw:space": "cosine"},
            )
        return self._collection

    def upsert_chunks(
        self,
        ids: list[str],
        embeddings: list[list[float]],
        documents: list[str],
        metadatas: list[dict[str, Any]],
    ) -> None:
        if not ids:
            return
        collection = self._get_collection()
        collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )

    def query_candidates(
        self,
        user_id: str,
        query_embedding: list[float],
        n_results: int = 20,
        document_id: str | None = None,
    ) -> list[VectorCandidate]:
        collection = self._get_collection()
        where: dict[str, Any] = {"user_id": user_id}
        if document_id is not None:
            where = {"$and": [{"user_id": user_id}, {"document_id": document_id}]}

        res = collection.query(
            query_embeddings=[query_embedding],
            n_results=n_results,
            where=where,
            include=["documents", "metadatas", "distances"],
        )

        ids_list = (res.get("ids") or [[]])[0]
        docs_list = (res.get("documents") or [[]])[0]
        metas_list = (res.get("metadatas") or [[]])[0]
        dists_list = (res.get("distances") or [[]])[0]

        candidates: list[VectorCandidate] = []
        for cid, doc_text, meta, dist in zip(
            ids_list, docs_list, metas_list, dists_list, strict=False
        ):
            sim = max(0.0, 1.0 - float(dist))
            candidates.append(
                VectorCandidate(
                    chunk_id=str(cid),
                    text=str(doc_text or ""),
                    metadata=dict(meta or {}),
                    cosine_similarity=sim,
                )
            )
        return candidates

    def delete_document_vectors(
        self, user_id: str, document_id: str, index_version: int | None = None
    ) -> None:
        collection = self._get_collection()
        conditions: list[dict[str, Any]] = [
            {"user_id": user_id},
            {"document_id": document_id},
        ]
        if index_version is not None:
            conditions.append({"index_version": index_version})
        collection.delete(where={"$and": conditions})

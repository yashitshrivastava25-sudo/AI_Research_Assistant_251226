import asyncio
from functools import lru_cache
from pathlib import Path

from sqlalchemy import asc, desc, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.llm.base import ChatMessageInput, LLMProvider, LLMRequest
from app.models.entities import Chunk, Document
from app.rag.chunker import chunk_segments
from app.rag.embeddings import EmbeddingProvider, FastEmbedProvider
from app.rag.extractor import extract_segments, validate_upload
from app.rag.vector_store import ChromaVectorStore, VectorStore
from app.schemas.documents import (
    ChunkPreview,
    DocumentDetailResponse,
    DocumentResponse,
    SearchHit,
    SearchResponse,
)
from app.services.chat_service import ensure_user_record


@lru_cache
def get_embedding_provider() -> FastEmbedProvider:
    return FastEmbedProvider(get_settings())


@lru_cache
def get_vector_store() -> ChromaVectorStore:
    return ChromaVectorStore(get_settings())


def _upload_root(settings: Settings) -> Path:
    root = Path(settings.upload_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _to_document_response(doc: Document, chunk_count: int) -> DocumentResponse:
    return DocumentResponse(
        id=doc.id,
        filename=doc.filename,
        mime_type=doc.mime_type,
        size_bytes=doc.size_bytes,
        status=doc.status,
        content_hash=doc.content_hash,
        page_count=doc.page_count,
        index_version=doc.index_version,
        chunk_count=chunk_count,
        error_message=doc.error_message,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


async def ingest_document(
    db: Session,
    settings: Settings,
    embedder: EmbeddingProvider,
    vector_store: VectorStore,
    user_id: str,
    email: str,
    name: str | None,
    filename: str,
    content_type: str | None,
    raw_bytes: bytes,
) -> DocumentResponse:
    """Validate, deduplicate, extract, chunk, embed, and store a document."""
    ensure_user_record(db, user_id, email, name)
    validated = validate_upload(filename, content_type, raw_bytes, settings.max_upload_mb)

    existing = db.scalar(
        select(Document).where(
            Document.user_id == user_id,
            Document.content_hash == validated.content_hash,
        )
    )
    if existing is not None:
        raise AppError(
            code="DUPLICATE_DOCUMENT",
            message=f"This file is already uploaded as '{existing.filename}'.",
            status_code=409,
        )

    segments, page_count = extract_segments(validated.extension, raw_bytes)
    text_chunks = chunk_segments(
        segments,
        chunk_size=1400,
        chunk_overlap=200,
        max_tokens=512,
        token_counter=embedder.count_tokens,
    )
    if not text_chunks:
        raise AppError(
            code="EMPTY_DOCUMENT",
            message="No chunks could be extracted from this document.",
            status_code=422,
        )

    # Save file outside web root under generated name
    dest_path = _upload_root(settings) / validated.stored_name
    await asyncio.to_thread(dest_path.write_bytes, raw_bytes)

    doc = Document(
        user_id=user_id,
        filename=validated.safe_filename,
        stored_name=validated.stored_name,
        mime_type=validated.mime_type,
        size_bytes=validated.size_bytes,
        status="indexing",
        content_hash=validated.content_hash,
        page_count=page_count,
        index_version=1,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    try:
        db_chunks = [
            Chunk(
                user_id=user_id,
                document_id=doc.id,
                ordinal=c.ordinal,
                text=c.text,
                page=c.page,
                embedding_model=settings.embedding_model,
                index_version=doc.index_version,
            )
            for c in text_chunks
        ]
        db.add_all(db_chunks)
        db.commit()
        for ch in db_chunks:
            db.refresh(ch)

        embeddings = await embedder.embed_passages([c.text for c in db_chunks])
        metadatas = [
            {
                "user_id": user_id,
                "document_id": doc.id,
                "document_name": doc.filename,
                "type": validated.extension.lstrip("."),
                "date": doc.created_at.isoformat(),
                "index_version": doc.index_version,
                "page": c.page if c.page is not None else -1,
            }
            for c in db_chunks
        ]
        await asyncio.to_thread(
            vector_store.upsert_chunks,
            [c.id for c in db_chunks],
            embeddings,
            [c.text for c in db_chunks],
            metadatas,
        )
        doc.status = "ready"
        db.commit()
        db.refresh(doc)
        return _to_document_response(doc, len(db_chunks))
    except Exception as exc:
        doc.status = "failed"
        doc.error_message = str(exc)[:500]
        db.commit()
        raise AppError(
            code="INDEXING_FAILED",
            message="Failed to index document embeddings.",
            status_code=500,
            retryable=True,
        ) from exc


def list_documents(db: Session, user_id: str) -> list[DocumentResponse]:
    docs = db.scalars(
        select(Document)
        .where(Document.user_id == user_id)
        .order_by(desc(Document.created_at))
    ).all()
    if not docs:
        return []
    count_rows = db.execute(
        select(Chunk.document_id, func.count(Chunk.id))
        .where(Chunk.user_id == user_id)
        .group_by(Chunk.document_id)
    ).all()
    counts: dict[str, int] = {str(row[0]): int(row[1]) for row in count_rows}
    return [_to_document_response(d, int(counts.get(d.id, 0))) for d in docs]


def get_document_detail(db: Session, user_id: str, document_id: str) -> DocumentDetailResponse:
    doc = db.scalar(
        select(Document).where(Document.id == document_id, Document.user_id == user_id)
    )
    if doc is None:
        raise AppError(code="NOT_FOUND", message="Document not found.", status_code=404)

    chunks = db.scalars(
        select(Chunk)
        .where(
            Chunk.document_id == doc.id,
            Chunk.user_id == user_id,
            Chunk.index_version == doc.index_version,
        )
        .order_by(asc(Chunk.ordinal))
    ).all()
    return DocumentDetailResponse(
        **_to_document_response(doc, len(chunks)).model_dump(),
        chunks=[ChunkPreview(id=c.id, ordinal=c.ordinal, page=c.page, text=c.text) for c in chunks],
    )


async def reindex_document(
    db: Session,
    settings: Settings,
    embedder: EmbeddingProvider,
    vector_store: VectorStore,
    user_id: str,
    document_id: str,
) -> DocumentResponse:
    """Build new index_version, upsert vectors, switch active version, and remove old."""
    doc = db.scalar(
        select(Document).where(Document.id == document_id, Document.user_id == user_id)
    )
    if doc is None:
        raise AppError(code="NOT_FOUND", message="Document not found.", status_code=404)

    file_path = _upload_root(settings) / doc.stored_name
    if not file_path.exists():
        raise AppError(
            code="SOURCE_FILE_MISSING",
            message="Stored source file could not be found for re-indexing.",
            status_code=404,
        )

    raw_bytes = await asyncio.to_thread(file_path.read_bytes)
    ext = Path(doc.filename).suffix.lower()
    segments, _ = extract_segments(ext, raw_bytes)
    text_chunks = chunk_segments(
        segments,
        chunk_size=1400,
        chunk_overlap=200,
        max_tokens=512,
        token_counter=embedder.count_tokens,
    )

    old_version = doc.index_version
    new_version = old_version + 1

    new_db_chunks = [
        Chunk(
            user_id=user_id,
            document_id=doc.id,
            ordinal=c.ordinal,
            text=c.text,
            page=c.page,
            embedding_model=settings.embedding_model,
            index_version=new_version,
        )
        for c in text_chunks
    ]
    db.add_all(new_db_chunks)
    db.commit()
    for ch in new_db_chunks:
        db.refresh(ch)

    embeddings = await embedder.embed_passages([c.text for c in new_db_chunks])
    metadatas = [
        {
            "user_id": user_id,
            "document_id": doc.id,
            "document_name": doc.filename,
            "type": ext.lstrip("."),
            "date": doc.created_at.isoformat(),
            "index_version": new_version,
            "page": c.page if c.page is not None else -1,
        }
        for c in new_db_chunks
    ]
    await asyncio.to_thread(
        vector_store.upsert_chunks,
        [c.id for c in new_db_chunks],
        embeddings,
        [c.text for c in new_db_chunks],
        metadatas,
    )

    # Switch active version, then clean up old version
    doc.index_version = new_version
    doc.status = "ready"
    db.commit()

    await asyncio.to_thread(vector_store.delete_document_vectors, user_id, doc.id, old_version)
    old_chunks = db.scalars(
        select(Chunk).where(
            Chunk.document_id == doc.id,
            Chunk.user_id == user_id,
            Chunk.index_version == old_version,
        )
    ).all()
    for oc in old_chunks:
        db.delete(oc)
    db.commit()
    db.refresh(doc)
    return _to_document_response(doc, len(new_db_chunks))


async def delete_document(
    db: Session,
    settings: Settings,
    vector_store: VectorStore,
    user_id: str,
    document_id: str,
) -> None:
    doc = db.scalar(
        select(Document).where(Document.id == document_id, Document.user_id == user_id)
    )
    if doc is None:
        raise AppError(code="NOT_FOUND", message="Document not found.", status_code=404)

    await asyncio.to_thread(vector_store.delete_document_vectors, user_id, doc.id, None)
    file_path = _upload_root(settings) / doc.stored_name
    if file_path.exists():
        await asyncio.to_thread(file_path.unlink)
    db.delete(doc)
    db.commit()


async def rewrite_search_query(
    query: str,
    llm: LLMProvider | None,
    settings: Settings,
    user_id: str,
    history_context: str = "",
) -> str:
    """Rewrite follow-up queries into standalone search queries using 20b when available."""
    if llm is None or not settings.groq_api_key or not history_context:
        return query
    try:
        resp = await llm.generate_text(
            LLMRequest(
                user_id=user_id,
                model=settings.groq_fast_model,
                max_completion_tokens=128,
                temperature=0.0,
                reasoning_effort="low",
                priority="chat",
                messages=[
                    ChatMessageInput(
                        role="system",
                        content=(
                            "Rewrite the user's follow-up question into a concise standalone "
                            "search query. Return only the rewritten query."
                        ),
                    ),
                    ChatMessageInput(
                        role="user",
                        content=f"Recent context:\n{history_context}\n\nQuestion: {query}",
                    ),
                ],
            )
        )
        rewritten = resp.content.strip()
        return rewritten or query
    except Exception:
        return query


async def search_documents(
    db: Session,
    settings: Settings,
    embedder: EmbeddingProvider,
    vector_store: VectorStore,
    user_id: str,
    query: str,
    top_k: int = 4,
    min_score: float = 0.0,
    document_id: str | None = None,
    llm: LLMProvider | None = None,
    history_context: str = "",
) -> SearchResponse:
    """Search user's documents: rewrite -> 20 Chroma candidates -> local rerank -> top K."""
    rewritten = await rewrite_search_query(query, llm, settings, user_id, history_context)
    query_vec = await embedder.embed_query(rewritten)
    candidates = await asyncio.to_thread(
        vector_store.query_candidates,
        user_id,
        query_vec,
        20,
        document_id,
    )
    if not candidates:
        return SearchResponse(query=query, rewritten_query=rewritten, hits=[])

    # Filter out stale index_version candidates
    active_docs = {
        d.id: d
        for d in db.scalars(select(Document).where(Document.user_id == user_id)).all()
    }
    filtered = [
        c
        for c in candidates
        if (doc := active_docs.get(str(c.metadata.get("document_id", "")))) is not None
        and int(c.metadata.get("index_version", 0)) == doc.index_version
    ]
    if not filtered:
        return SearchResponse(query=query, rewritten_query=rewritten, hits=[])

    rerank_scores = await embedder.rerank(rewritten, [c.text for c in filtered])
    scored = sorted(
        zip(filtered, rerank_scores, strict=False),
        key=lambda item: item[1],
        reverse=True,
    )

    hits: list[SearchHit] = []
    for cand, _r_score in scored[:top_k]:
        # Bound cosine similarity to [0, 1]
        score = max(0.0, min(1.0, cand.cosine_similarity))
        if score < min_score:
            continue
        doc_id = str(cand.metadata.get("document_id", ""))
        doc_obj = active_docs.get(doc_id)
        fallback_name = str(cand.metadata.get("document_name", "Document"))
        doc_name = doc_obj.filename if doc_obj else fallback_name
        raw_page = cand.metadata.get("page", -1)
        page = int(raw_page) if isinstance(raw_page, int) and raw_page > 0 else None
        hits.append(
            SearchHit(
                index=len(hits) + 1,
                chunk_id=cand.chunk_id,
                document_id=doc_id,
                document_name=doc_name,
                page=page,
                excerpt=cand.text[:400],
                score=round(score, 4),
            )
        )

    return SearchResponse(query=query, rewritten_query=rewritten, hits=hits)

from datetime import datetime

from pydantic import BaseModel, Field


class DocumentResponse(BaseModel):
    id: str
    filename: str
    mime_type: str
    size_bytes: int
    status: str
    content_hash: str
    page_count: int | None
    index_version: int
    chunk_count: int
    error_message: str | None
    created_at: datetime
    updated_at: datetime


class ChunkPreview(BaseModel):
    id: str
    ordinal: int
    page: int | None
    text: str


class DocumentDetailResponse(DocumentResponse):
    chunks: list[ChunkPreview]


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=4, ge=1, le=20)
    min_score: float = Field(default=0.0, ge=0.0, le=1.0)
    document_id: str | None = None


class SearchHit(BaseModel):
    index: int
    chunk_id: str
    document_id: str
    document_name: str
    page: int | None
    excerpt: str
    score: float


class SearchResponse(BaseModel):
    query: str
    rewritten_query: str
    hits: list[SearchHit]

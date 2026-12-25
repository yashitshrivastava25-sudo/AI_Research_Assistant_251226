from datetime import UTC, datetime

import httpx
from pydantic import BaseModel, Field
from sqlalchemy import desc, select

from app.core.config import Settings
from app.core.errors import AppError
from app.models.entities import Chunk, Document, ResearchTask
from app.rag.embeddings import EmbeddingProvider
from app.rag.vector_store import VectorStore
from app.services import rag_service
from app.tools.base import ToolContext, ToolSpec

# --- Tool Input/Output Models ---


class WebSearchInput(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    max_results: int = Field(default=5, ge=1, le=5)


class WebSearchResultItem(BaseModel):
    title: str
    url: str
    content: str
    score: float = 0.0
    retrieved_at: str


class WebSearchOutput(BaseModel):
    query: str
    results: list[WebSearchResultItem]


class VectorSearchInput(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=4, ge=1, le=10)
    min_score: float = Field(default=0.25, ge=0.0, le=1.0)


class VectorSearchHitItem(BaseModel):
    chunk_id: str
    document_id: str
    document_name: str
    page: int | None
    excerpt: str
    score: float


class VectorSearchOutput(BaseModel):
    query: str
    hits: list[VectorSearchHitItem]


class GetChunkInput(BaseModel):
    chunk_id: str = Field(min_length=1, max_length=64)


class GetChunkOutput(BaseModel):
    chunk_id: str
    document_id: str
    document_name: str
    page: int | None
    text: str


class ListDocumentsInput(BaseModel):
    limit: int = Field(default=20, ge=1, le=100)


class DocumentSummaryItem(BaseModel):
    id: str
    filename: str
    status: str
    page_count: int | None


class ListDocumentsOutput(BaseModel):
    documents: list[DocumentSummaryItem]


class QueryHistoryInput(BaseModel):
    limit: int = Field(default=10, ge=1, le=50)


class HistoryTaskItem(BaseModel):
    id: str
    objective: str
    status: str
    tokens_used: int
    created_at: str


class QueryHistoryOutput(BaseModel):
    tasks: list[HistoryTaskItem]


# --- Builders ---


def build_web_search_tool(settings: Settings) -> ToolSpec[WebSearchInput, WebSearchOutput]:
    def _available() -> tuple[bool, str | None]:
        if not settings.tavily_api_key:
            return False, "Unavailable: configure TAVILY_API_KEY in .env to enable web search."
        return True, None

    async def _run(inp: WebSearchInput, _ctx: ToolContext) -> WebSearchOutput:
        limit = min(5, inp.max_results)
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": settings.tavily_api_key,
                    "query": inp.query,
                    "max_results": limit,
                    "include_answer": False,
                },
            )
        if resp.status_code in (401, 403):
            raise AppError(
                code="TAVILY_AUTH_ERROR",
                message="Tavily API key is invalid or unauthorized.",
                status_code=502,
                retryable=False,
            )
        if resp.status_code == 429:
            raise AppError(
                code="TAVILY_RATE_LIMIT",
                message="Tavily rate limit reached.",
                status_code=429,
                retryable=True,
            )
        resp.raise_for_status()
        data = resp.json()
        now_iso = datetime.now(UTC).isoformat()
        items = [
            WebSearchResultItem(
                title=str(r.get("title") or "Untitled"),
                url=str(r.get("url") or ""),
                content=str(r.get("content") or "")[:2000],
                score=float(r.get("score") or 0.0),
                retrieved_at=now_iso,
            )
            for r in (data.get("results") or [])[:limit]
            if r.get("url")
        ]
        return WebSearchOutput(query=inp.query, results=items)

    return ToolSpec(
        name="web_search",
        description="Search the public web using Tavily (max 5 results per query).",
        input_model=WebSearchInput,
        output_model=WebSearchOutput,
        permitted_agents=frozenset({"research", "chat"}),
        timeout_seconds=20.0,
        max_retries=2,
        availability_check=_available,
        handler=_run,
    )


def build_vector_search_tool(
    settings: Settings,
    embedder: EmbeddingProvider,
    vector_store: VectorStore,
) -> ToolSpec[VectorSearchInput, VectorSearchOutput]:
    async def _run(inp: VectorSearchInput, ctx: ToolContext) -> VectorSearchOutput:
        res = await rag_service.search_documents(
            db=ctx.db,
            settings=settings,
            embedder=embedder,
            vector_store=vector_store,
            user_id=ctx.user_id,
            query=inp.query,
            top_k=inp.top_k,
            min_score=inp.min_score,
        )
        return VectorSearchOutput(
            query=inp.query,
            hits=[
                VectorSearchHitItem(
                    chunk_id=h.chunk_id,
                    document_id=h.document_id,
                    document_name=h.document_name,
                    page=h.page,
                    excerpt=h.excerpt,
                    score=h.score,
                )
                for h in res.hits
            ],
        )

    return ToolSpec(
        name="vector_search",
        description="Search the authenticated user's uploaded documents.",
        input_model=VectorSearchInput,
        output_model=VectorSearchOutput,
        permitted_agents=frozenset({"knowledge", "analysis", "chat"}),
        timeout_seconds=20.0,
        max_retries=1,
        availability_check=lambda: (True, None),
        handler=_run,
    )


def build_get_chunk_tool() -> ToolSpec[GetChunkInput, GetChunkOutput]:
    async def _run(inp: GetChunkInput, ctx: ToolContext) -> GetChunkOutput:
        chunk = ctx.db.scalar(
            select(Chunk).where(Chunk.id == inp.chunk_id, Chunk.user_id == ctx.user_id)
        )
        if chunk is None:
            raise AppError(code="NOT_FOUND", message="Chunk not found.", status_code=404)
        doc = ctx.db.scalar(
            select(Document).where(
                Document.id == chunk.document_id, Document.user_id == ctx.user_id
            )
        )
        return GetChunkOutput(
            chunk_id=chunk.id,
            document_id=chunk.document_id,
            document_name=doc.filename if doc else "Document",
            page=chunk.page,
            text=chunk.text,
        )

    return ToolSpec(
        name="get_document_chunk",
        description="Fetch a single document chunk owned by the user.",
        input_model=GetChunkInput,
        output_model=GetChunkOutput,
        permitted_agents=frozenset({"knowledge", "analysis", "chat"}),
        timeout_seconds=10.0,
        max_retries=0,
        availability_check=lambda: (True, None),
        handler=_run,
    )


def build_list_documents_tool() -> ToolSpec[ListDocumentsInput, ListDocumentsOutput]:
    async def _run(inp: ListDocumentsInput, ctx: ToolContext) -> ListDocumentsOutput:
        docs = ctx.db.scalars(
            select(Document)
            .where(Document.user_id == ctx.user_id)
            .order_by(desc(Document.created_at))
            .limit(inp.limit)
        ).all()
        return ListDocumentsOutput(
            documents=[
                DocumentSummaryItem(
                    id=d.id,
                    filename=d.filename,
                    status=d.status,
                    page_count=d.page_count,
                )
                for d in docs
            ]
        )

    return ToolSpec(
        name="list_documents",
        description="List documents uploaded by the authenticated user.",
        input_model=ListDocumentsInput,
        output_model=ListDocumentsOutput,
        permitted_agents=frozenset({"planner", "knowledge", "chat"}),
        timeout_seconds=10.0,
        max_retries=0,
        availability_check=lambda: (True, None),
        handler=_run,
    )


def build_query_history_tool() -> ToolSpec[QueryHistoryInput, QueryHistoryOutput]:
    async def _run(inp: QueryHistoryInput, ctx: ToolContext) -> QueryHistoryOutput:
        tasks = ctx.db.scalars(
            select(ResearchTask)
            .where(ResearchTask.user_id == ctx.user_id)
            .order_by(desc(ResearchTask.created_at))
            .limit(inp.limit)
        ).all()
        return QueryHistoryOutput(
            tasks=[
                HistoryTaskItem(
                    id=t.id,
                    objective=t.objective,
                    status=t.status,
                    tokens_used=t.tokens_used,
                    created_at=t.created_at.isoformat(),
                )
                for t in tasks
            ]
        )

    return ToolSpec(
        name="query_research_history",
        description="List previous research tasks for the authenticated user.",
        input_model=QueryHistoryInput,
        output_model=QueryHistoryOutput,
        permitted_agents=frozenset({"planner", "analysis", "chat"}),
        timeout_seconds=10.0,
        max_retries=0,
        availability_check=lambda: (True, None),
        handler=_run,
    )

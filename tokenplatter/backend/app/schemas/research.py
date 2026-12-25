from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

SubtaskAgent = Literal["research", "knowledge", "analysis"]


class PlanSubtask(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=200)
    agent: SubtaskAgent
    depends_on: list[str] = Field(default_factory=list)
    queries: list[str] = Field(default_factory=list)


class ResearchPlan(BaseModel):
    goal: str = Field(min_length=1, max_length=500)
    subtasks: list[PlanSubtask] = Field(default_factory=list, max_length=4)
    needs_web: bool = False
    needs_documents: bool = True
    clarifying_question: str | None = None


class ResearchCreateRequest(BaseModel):
    objective: str = Field(min_length=3, max_length=4000)
    use_documents: bool = True
    use_web: bool = False


class ResearchPlanUpdateRequest(BaseModel):
    plan: ResearchPlan | None = None


class ResearchApproveRequest(BaseModel):
    approved: bool
    note: str | None = None


class SourceResponse(BaseModel):
    id: str
    kind: str
    chunk_id: str | None
    url: str | None
    title: str
    excerpt: str
    score: float | None
    retrieved_at: datetime


class ResearchEventResponse(BaseModel):
    sequence: int
    event_type: str
    payload: dict[str, Any]
    created_at: datetime


class ResearchTaskResponse(BaseModel):
    id: str
    objective: str
    plan: dict[str, Any] | None
    status: str
    tokens_used: int
    estimated_tokens: int
    error_message: str | None
    created_at: datetime
    updated_at: datetime


class ResearchTaskDetailResponse(ResearchTaskResponse):
    sources: list[SourceResponse]
    events: list[ResearchEventResponse]


class AgentActivityItem(BaseModel):
    agent_name: str
    role: str
    model: str | None
    status: str
    current_task_id: str | None
    current_task_objective: str | None
    last_tool: str | None
    last_error: str | None
    started_at: datetime | None
    updated_at: datetime | None
    recent_logs: list[str]


class AgentActivityResponse(BaseModel):
    agents: list[AgentActivityItem]
    pipeline_edges: list[tuple[str, str]]

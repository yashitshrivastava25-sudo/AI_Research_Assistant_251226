import operator
from typing import Annotated, Any, TypedDict


class EvidenceNote(TypedDict):
    source_id: str
    kind: str  # document | web
    title: str
    ref: str  # document name + page OR url
    summary: str
    score: float
    retrieved_at: str


class ResearchBudget(TypedDict):
    max_tokens: int
    tokens_used: int
    max_model_calls: int
    model_calls_used: int


class ResearchState(TypedDict, total=False):
    task_id: str
    user_id: str
    objective: str
    use_documents: bool
    use_web: bool
    plan: dict[str, Any]
    document_evidence: Annotated[list[EvidenceNote], operator.add]
    web_evidence: Annotated[list[EvidenceNote], operator.add]
    findings: dict[str, Any]
    verification: dict[str, Any]
    report_id: str | None
    errors: Annotated[list[str], operator.add]
    budget: ResearchBudget
    status: str
    approval_required: bool
    approval_reason: str | None
    approval_granted: bool

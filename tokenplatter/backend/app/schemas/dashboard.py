from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    app: str
    database: str
    dev_auth_bypass: bool = False


class DashboardCounts(BaseModel):
    total_tasks: int
    completed_tasks: int
    documents: int
    reports: int
    conversations: int


class ModelUsageToday(BaseModel):
    model: str
    input_tokens: int
    output_tokens: int


class DashboardResponse(BaseModel):
    user_email: str
    user_name: str | None
    counts: DashboardCounts
    tokens_today: list[ModelUsageToday]

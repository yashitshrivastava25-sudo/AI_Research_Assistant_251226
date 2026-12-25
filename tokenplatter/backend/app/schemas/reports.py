from datetime import datetime

from pydantic import BaseModel


class ReportResponse(BaseModel):
    id: str
    task_id: str
    title: str
    version: int
    created_at: datetime
    updated_at: datetime


class ReportDetailResponse(ReportResponse):
    content_markdown: str

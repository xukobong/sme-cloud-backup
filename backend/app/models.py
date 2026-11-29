from pydantic import BaseModel, Field
from typing import Literal

class Configuration(BaseModel):
    source_path: str = ''
    schedule_minutes: int = Field(default=1440, ge=15, le=10080)
    scheduled_enabled: bool = False

class RestoreRequest(BaseModel):
    snapshot_id: str = Field(min_length=8, max_length=128, pattern=r'^[a-fA-F0-9]+$')

class JobResponse(BaseModel):
    job_id: str
    message: str

class JobRecord(BaseModel):
    id: str
    kind: Literal['init','backup','restore','verify']
    status: Literal['queued','running','completed','failed','skipped']
    started_at: str
    ended_at: str | None = None
    duration_seconds: float | None = None
    message: str | None = None
    details: dict | None = None

from typing import Literal, Optional
from pydantic import BaseModel, Field


class NoteCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200, examples=["FastAPI Deployment Checklist"])
    content: str = Field(..., min_length=1, examples=["Configure systemd service and verify journalctl logs."])
    tags: list[str] = Field(default_factory=list, examples=[["fastapi", "linux"]])


class NoteUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    content: Optional[str] = Field(default=None, min_length=1)
    tags: Optional[list[str]] = None


class NoteResponse(BaseModel):
    id: int
    title: str
    content: str
    tags: list[str]
    created_at: str
    updated_at: str


class NoteListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[NoteResponse]


class NoteSummaryResponse(BaseModel):
    note_id: int
    title: str
    summary: str
    model: str
    response_time_ms: int


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=4000, examples=["What is systemd used for in Linux?"])
    use_notes_context: bool = Field(
        default=False,
        description="When true, injects top matching saved notes as context for the local LLM.",
    )
    model: Optional[str] = Field(
        default=None,
        description="Optional Ollama model override (defaults to OLLAMA_MODEL from .env).",
    )


class QAResponse(BaseModel):
    id: int
    question: str
    answer: str
    model: str
    used_notes_context: bool
    source_note_ids: list[int]
    response_time_ms: int
    created_at: str


class QAHistoryListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[QAResponse]


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    database: Literal["up", "down"]
    ollama: Literal["up", "down"]
    model: str
    available_models: list[str]

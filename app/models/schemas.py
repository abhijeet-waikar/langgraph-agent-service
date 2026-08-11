from typing import Any

from pydantic import BaseModel


class ThreadOut(BaseModel):
    thread_id: str


class ThreadSummaryOut(BaseModel):
    thread_id: str
    last_activity: str
    preview: str | None = None


class ThreadStateOut(BaseModel):
    thread_id: str
    messages: list[dict[str, Any]]
    pending_interrupt: dict[str, Any] | None = None


class MessageCreate(BaseModel):
    content: str


class ApprovalRequest(BaseModel):
    approved: bool


class DocumentCreate(BaseModel):
    title: str
    text: str


class DocumentOut(BaseModel):
    id: int
    title: str


class CheckpointOut(BaseModel):
    step: int
    next: list[str]
    messages: list[dict[str, Any]]

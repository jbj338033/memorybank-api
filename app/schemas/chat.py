from pydantic import BaseModel
from uuid import UUID
from datetime import datetime
from typing import Any, Optional, List


class ChatRequest(BaseModel):
    message: str


class SourceItem(BaseModel):
    note_id: UUID
    description: Optional[str]


class ChatResponse(BaseModel):
    answer: str
    sources: List[SourceItem]


class QuestionBounds(BaseModel):
    x: float
    y: float
    width: float
    height: float


class HandwritingChatResponse(BaseModel):
    question_text: str
    answer: str
    sources: List[SourceItem]


class ChatHistoryItem(BaseModel):
    id: UUID
    question: str
    answer: str
    sources: Optional[List[Any]]
    created_at: datetime

    class Config:
        from_attributes = True

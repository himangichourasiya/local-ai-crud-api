import json
from typing import Any

from sqlalchemy import Boolean, Column, Integer, String, Text

from app.database import Base


class Note(Base):
    """SQLAlchemy ORM model for stored notes."""

    __tablename__ = "notes"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    title = Column(String(200), nullable=False)
    content = Column(Text, nullable=False)
    tags = Column(Text, nullable=False, default="[]")
    created_at = Column(String, nullable=False)
    updated_at = Column(String, nullable=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "content": self.content,
            "tags": json.loads(self.tags or "[]"),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


class QAHistory(Base):
    """SQLAlchemy ORM model for local AI Q&A history."""

    __tablename__ = "qa_history"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=False)
    model = Column(String(100), nullable=False)
    used_notes_context = Column(Boolean, nullable=False, default=False)
    source_note_ids = Column(Text, nullable=False, default="[]")
    response_time_ms = Column(Integer, nullable=False)
    created_at = Column(String, nullable=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "question": self.question,
            "answer": self.answer,
            "model": self.model,
            "used_notes_context": bool(self.used_notes_context),
            "source_note_ids": json.loads(self.source_note_ids or "[]"),
            "response_time_ms": self.response_time_ms,
            "created_at": self.created_at,
        }

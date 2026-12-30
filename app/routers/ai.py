from datetime import datetime, timezone
import json
import re
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Note, QAHistory
from app.schemas import AskRequest, QAHistoryListResponse, QAResponse
from app.services.ollama import OllamaServiceError, generate_answer

router = APIRouter(prefix="/ai", tags=["Local AI (Ollama)"])

_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "what", "when",
    "where", "which", "who", "how", "why", "about", "into", "your", "have",
    "does", "are", "was", "were", "can", "could", "should", "would",
}


def _find_relevant_notes(db: Session, question: str, limit: int = 3) -> list[Note]:
    """Lightweight keyword search across notes via SQLAlchemy for optional AI context."""
    tokens = [
        tok for tok in re.findall(r"[a-zA-Z0-9]{3,}", question.lower())
        if tok not in _STOPWORDS
    ]
    if not tokens:
        return db.query(Note).order_by(Note.updated_at.desc(), Note.id.desc()).limit(limit).all()

    unique_tokens = list(dict.fromkeys(tokens))[:8]
    all_notes = db.query(Note).order_by(Note.updated_at.desc(), Note.id.desc()).all()

    scored: list[tuple[int, Note]] = []
    for note in all_notes:
        title_lower = note.title.lower()
        content_lower = note.content.lower()
        score = sum(
            (2 if tok in title_lower else 0) + (1 if tok in content_lower else 0)
            for tok in unique_tokens
        )
        if score > 0:
            scored.append((score, note))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [note for _, note in scored[:limit]]


@router.post("/ask", response_model=QAResponse, status_code=status.HTTP_201_CREATED)
async def ask_ai(payload: AskRequest, db: Session = Depends(get_db)) -> dict:
    source_note_ids: list[int] = []
    prompt = payload.question
    system_prompt = "You are a helpful, accurate assistant. Keep answers clear and concise."

    if payload.use_notes_context:
        matched_notes = _find_relevant_notes(db, payload.question, limit=3)
        if matched_notes:
            source_note_ids = [n.id for n in matched_notes]
            context_blocks = [
                f"[Note #{n.id}] {n.title}: {n.content}"
                for n in matched_notes
            ]
            context_text = "\n".join(context_blocks)
            prompt = (
                "Use the following saved notes as context if relevant to the question.\n\n"
                f"{context_text}\n\n"
                f"Question: {payload.question}"
            )

    try:
        answer, model_used, elapsed_ms = await generate_answer(
            prompt=prompt,
            model=payload.model,
            system_prompt=system_prompt,
        )
    except OllamaServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    record = QAHistory(
        question=payload.question.strip(),
        answer=answer.strip(),
        model=model_used,
        used_notes_context=payload.use_notes_context and bool(source_note_ids),
        source_note_ids=json.dumps(source_note_ids),
        response_time_ms=elapsed_ms,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record.to_dict()


@router.get("/history", response_model=QAHistoryListResponse)
def list_qa_history(
    search: Optional[str] = Query(default=None, description="Keyword search in questions and answers"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(QAHistory)
    if search and search.strip():
        like_term = f"%{search.strip()}%"
        query = query.filter(
            or_(QAHistory.question.ilike(like_term), QAHistory.answer.ilike(like_term))
        )

    total = query.count()
    rows = (
        query.order_by(QAHistory.created_at.desc(), QAHistory.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {"total": total, "limit": limit, "offset": offset, "items": [row.to_dict() for row in rows]}


@router.get("/history/{qa_id}", response_model=QAResponse)
def get_qa_record(qa_id: int, db: Session = Depends(get_db)) -> dict:
    record = db.query(QAHistory).filter(QAHistory.id == qa_id).first()
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Q&A record {qa_id} not found.")
    return record.to_dict()


@router.delete("/history/{qa_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_qa_record(qa_id: int, db: Session = Depends(get_db)) -> Response:
    record = db.query(QAHistory).filter(QAHistory.id == qa_id).first()
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Q&A record {qa_id} not found.")
    db.delete(record)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

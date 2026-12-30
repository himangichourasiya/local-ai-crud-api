from datetime import datetime, timezone
import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Note
from app.schemas import NoteCreate, NoteListResponse, NoteResponse, NoteSummaryResponse, NoteUpdate
from app.services.ollama import OllamaServiceError, generate_answer

router = APIRouter(prefix="/notes", tags=["Notes CRUD"])


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_tags(tags: list[str]) -> list[str]:
    return sorted({t.strip().lower() for t in tags if t.strip()})


@router.post("", response_model=NoteResponse, status_code=status.HTTP_201_CREATED)
def create_note(payload: NoteCreate, db: Session = Depends(get_db)) -> dict:
    now = _utc_now()
    note = Note(
        title=payload.title.strip(),
        content=payload.content.strip(),
        tags=json.dumps(_normalize_tags(payload.tags)),
        created_at=now,
        updated_at=now,
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return note.to_dict()


@router.get("", response_model=NoteListResponse)
def list_notes(
    search: Optional[str] = Query(default=None, description="Keyword search in title and content"),
    tag: Optional[str] = Query(default=None, description="Filter by exact tag"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(Note)

    if search and search.strip():
        like_term = f"%{search.strip()}%"
        query = query.filter(or_(Note.title.ilike(like_term), Note.content.ilike(like_term)))

    if tag and tag.strip():
        tag_pattern = f'%"{tag.strip().lower()}"%'
        query = query.filter(Note.tags.like(tag_pattern))

    total = query.count()
    rows = (
        query.order_by(Note.updated_at.desc(), Note.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {"total": total, "limit": limit, "offset": offset, "items": [row.to_dict() for row in rows]}


@router.get("/{note_id}", response_model=NoteResponse)
def get_note(note_id: int, db: Session = Depends(get_db)) -> dict:
    note = db.query(Note).filter(Note.id == note_id).first()
    if not note:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Note {note_id} not found.")
    return note.to_dict()


@router.put("/{note_id}", response_model=NoteResponse)
def update_note(note_id: int, payload: NoteUpdate, db: Session = Depends(get_db)) -> dict:
    if payload.title is None and payload.content is None and payload.tags is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide at least one field (title, content, or tags) to update.",
        )

    note = db.query(Note).filter(Note.id == note_id).first()
    if not note:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Note {note_id} not found.")

    if payload.title is not None:
        note.title = payload.title.strip()
    if payload.content is not None:
        note.content = payload.content.strip()
    if payload.tags is not None:
        note.tags = json.dumps(_normalize_tags(payload.tags))
    note.updated_at = _utc_now()

    db.commit()
    db.refresh(note)
    return note.to_dict()


@router.delete("/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(note_id: int, db: Session = Depends(get_db)) -> Response:
    note = db.query(Note).filter(Note.id == note_id).first()
    if not note:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Note {note_id} not found.")
    db.delete(note)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{note_id}/summarize", response_model=NoteSummaryResponse)
async def summarize_note(note_id: int, db: Session = Depends(get_db)) -> dict:
    note = db.query(Note).filter(Note.id == note_id).first()
    if not note:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Note {note_id} not found.")

    prompt = (
        "Summarize the following note in at most two clear, concise sentences.\n\n"
        f"Title: {note.title}\n"
        f"Content: {note.content}"
    )
    try:
        summary, model_used, elapsed_ms = await generate_answer(
            prompt=prompt,
            system_prompt="You are a concise technical assistant.",
        )
    except OllamaServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return {
        "note_id": note.id,
        "title": note.title,
        "summary": summary,
        "model": model_used,
        "response_time_ms": elapsed_ms,
    }

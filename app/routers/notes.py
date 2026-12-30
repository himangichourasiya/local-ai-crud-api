from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Response, status

from app import database
from app.schemas import NoteCreate, NoteListResponse, NoteResponse, NoteSummaryResponse, NoteUpdate
from app.services.ollama import OllamaServiceError, generate_answer

router = APIRouter(prefix="/notes", tags=["Notes CRUD"])


@router.post("", response_model=NoteResponse, status_code=status.HTTP_201_CREATED)
def create_note(payload: NoteCreate) -> dict:
    return database.create_note(
        title=payload.title,
        content=payload.content,
        tags=payload.tags,
    )


@router.get("", response_model=NoteListResponse)
def list_notes(
    search: Optional[str] = Query(default=None, description="Keyword search in title and content"),
    tag: Optional[str] = Query(default=None, description="Filter by exact tag"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> dict:
    items, total = database.list_notes(search=search, tag=tag, limit=limit, offset=offset)
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@router.get("/{note_id}", response_model=NoteResponse)
def get_note(note_id: int) -> dict:
    note = database.get_note(note_id)
    if not note:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Note {note_id} not found.")
    return note


@router.put("/{note_id}", response_model=NoteResponse)
def update_note(note_id: int, payload: NoteUpdate) -> dict:
    if payload.title is None and payload.content is None and payload.tags is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide at least one field (title, content, or tags) to update.",
        )
    updated = database.update_note(
        note_id=note_id,
        title=payload.title,
        content=payload.content,
        tags=payload.tags,
    )
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Note {note_id} not found.")
    return updated


@router.delete("/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(note_id: int) -> Response:
    deleted = database.delete_note(note_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Note {note_id} not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{note_id}/summarize", response_model=NoteSummaryResponse)
async def summarize_note(note_id: int) -> dict:
    note = database.get_note(note_id)
    if not note:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Note {note_id} not found.")

    prompt = (
        "Summarize the following note in at most two clear, concise sentences.\n\n"
        f"Title: {note['title']}\n"
        f"Content: {note['content']}"
    )
    try:
        summary, model_used, elapsed_ms = await generate_answer(
            prompt=prompt,
            system_prompt="You are a concise technical assistant.",
        )
    except OllamaServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return {
        "note_id": note["id"],
        "title": note["title"],
        "summary": summary,
        "model": model_used,
        "response_time_ms": elapsed_ms,
    }

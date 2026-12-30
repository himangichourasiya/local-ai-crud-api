from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Response, status

from app import database
from app.schemas import AskRequest, QAHistoryListResponse, QAResponse
from app.services.ollama import OllamaServiceError, generate_answer

router = APIRouter(prefix="/ai", tags=["Local AI (Ollama)"])


@router.post("/ask", response_model=QAResponse, status_code=status.HTTP_201_CREATED)
async def ask_ai(payload: AskRequest) -> dict:
    source_note_ids: list[int] = []
    prompt = payload.question
    system_prompt = "You are a helpful, accurate assistant. Keep answers clear and concise."

    if payload.use_notes_context:
        matched_notes = database.find_relevant_notes(payload.question, limit=3)
        if matched_notes:
            source_note_ids = [n["id"] for n in matched_notes]
            context_blocks = [
                f"[Note #{n['id']}] {n['title']}: {n['content']}"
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

    return database.create_qa_record(
        question=payload.question,
        answer=answer,
        model=model_used,
        used_notes_context=payload.use_notes_context and bool(source_note_ids),
        source_note_ids=source_note_ids,
        response_time_ms=elapsed_ms,
    )


@router.get("/history", response_model=QAHistoryListResponse)
def list_qa_history(
    search: Optional[str] = Query(default=None, description="Keyword search in questions and answers"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> dict:
    items, total = database.list_qa_history(search=search, limit=limit, offset=offset)
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@router.get("/history/{qa_id}", response_model=QAResponse)
def get_qa_record(qa_id: int) -> dict:
    record = database.get_qa_record(qa_id)
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Q&A record {qa_id} not found.")
    return record


@router.delete("/history/{qa_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_qa_record(qa_id: int) -> Response:
    deleted = database.delete_qa_record(qa_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Q&A record {qa_id} not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)

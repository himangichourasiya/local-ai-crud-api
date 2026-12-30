from contextlib import asynccontextmanager
import logging
import time
from typing import AsyncIterator

from fastapi import Depends, FastAPI, Request
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import check_db_health, dispose_db, get_db, init_db
from app.routers import ai, notes
from app.schemas import HealthResponse
from app.services.ollama import check_ollama_health

settings = get_settings()
logging.basicConfig(
    level=getattr(logging, settings.log_level, logging.INFO),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("local-ai-crud-api")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    init_db()
    logger.info("Database initialized at %s", get_settings().database_path)
    yield
    dispose_db()
    logger.info("Shutting down Local AI CRUD API")


app = FastAPI(
    title="Local AI-Powered CRUD API",
    description=(
        "FastAPI backend with SQLite + SQLAlchemy ORM persistence, local Ollama LLM Q&A (/ai/ask), "
        "optional note-grounded context, and systemd deployment support."
    ),
    version="1.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000
    logger.info(
        "%s %s -> %d (%.1fms)",
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
    )
    return response


@app.get("/", tags=["System"])
def root() -> dict[str, str]:
    return {
        "service": "Local AI-Powered CRUD API",
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health", response_model=HealthResponse, tags=["System"])
async def health_check(db: Session = Depends(get_db)) -> dict:
    current_settings = get_settings()
    db_ok = check_db_health(db)
    ollama_ok, available_models = await check_ollama_health()
    overall = "ok" if (db_ok and ollama_ok) else "degraded"
    return {
        "status": overall,
        "database": "up" if db_ok else "down",
        "ollama": "up" if ollama_ok else "down",
        "model": current_settings.ollama_model,
        "available_models": available_models,
    }


app.include_router(notes.router)
app.include_router(ai.router)

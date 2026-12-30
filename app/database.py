from pathlib import Path
from typing import Iterator, Optional

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from app.config import get_settings

Base = declarative_base()

_engine: Optional[Engine] = None
_SessionLocal: Optional[sessionmaker] = None
_current_db_path: Optional[str] = None


def _build_sqlite_url(db_path: str) -> str:
    if db_path == ":memory:":
        return "sqlite:///:memory:"
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{db_path}"


def configure_engine(db_path: Optional[str] = None) -> Engine:
    """Create or reconfigure the SQLAlchemy engine and session factory."""
    global _engine, _SessionLocal, _current_db_path
    target_path = db_path or get_settings().database_path

    if _engine is not None and _current_db_path == target_path:
        return _engine

    if _engine is not None:
        _engine.dispose()

    _engine = create_engine(
        _build_sqlite_url(target_path),
        connect_args={"check_same_thread": False},
    )
    _SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=_engine)
    _current_db_path = target_path
    return _engine


# Default module-level engine and SessionLocal
engine = configure_engine()
SessionLocal = _SessionLocal


def get_db() -> Iterator[Session]:
    """FastAPI dependency that yields a SQLAlchemy database session."""
    configure_engine()
    assert _SessionLocal is not None
    db = _SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create all SQLAlchemy ORM tables if they do not exist."""
    import app.models  # noqa: F401 - register ORM models with Base.metadata

    active_engine = configure_engine()
    Base.metadata.create_all(bind=active_engine)


def dispose_db() -> None:
    """Dispose of the current SQLAlchemy engine and close pooled connections."""
    global _engine, _SessionLocal, _current_db_path
    if _engine is not None:
        _engine.dispose()
        _engine = None
        _SessionLocal = None
        _current_db_path = None


def check_db_health(db: Session) -> bool:
    """Return True if SQLite accepts a basic query through SQLAlchemy."""
    try:
        db.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        return False

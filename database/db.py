"""SQLAlchemy database engine, session lifecycle, and initialization utilities."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Generator, Optional

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from config import DATABASE_URL
from database.models import Base


def _configure_sqlite(db_engine: Engine) -> None:
    """Enable SQLite foreign keys and WAL journal mode for concurrency."""

    @event.listens_for(db_engine, "connect")
    def set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()


def create_db_engine(db_url: str = DATABASE_URL) -> Engine:
    """Create and configure a SQLAlchemy Engine."""
    connect_args = {"check_same_thread": False} if db_url.startswith("sqlite") else {}
    eng = create_engine(db_url, echo=False, future=True, connect_args=connect_args)
    if db_url.startswith("sqlite"):
        _configure_sqlite(eng)
    return eng


engine: Engine = create_db_engine(DATABASE_URL)
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


def init_db(target_engine: Optional[Engine] = None) -> None:
    """Create all tables if they do not exist."""
    eng = target_engine or engine
    Base.metadata.create_all(bind=eng)


def reset_db(target_engine: Optional[Engine] = None) -> None:
    """Drop and recreate all tables. Useful for demos and automated tests."""
    eng = target_engine or engine
    Base.metadata.drop_all(bind=eng)
    Base.metadata.create_all(bind=eng)


def build_session_factory(db_path: Optional[Path] = None) -> tuple[Engine, sessionmaker]:
    """Create an isolated engine and sessionmaker (ideal for unit tests)."""
    url = f"sqlite:///{db_path}" if db_path else "sqlite:///:memory:"
    eng = create_db_engine(url)
    init_db(eng)
    factory = sessionmaker(
        bind=eng,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    return eng, factory


@contextmanager
def get_session(
    factory: Optional[sessionmaker] = None,
) -> Generator[Session, None, None]:
    """Context-managed database session with automatic commit/rollback."""
    session_cls = factory or SessionLocal
    session = session_cls()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

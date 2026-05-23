from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from db.schema import Base

DEFAULT_DB_PATH = Path(
    os.environ.get(
        "SPEND_ANALYZER_DB",
        Path(__file__).resolve().parents[1] / "data" / "spend_analyzer.db",
    )
)

_engine: Optional[Engine] = None
_SessionLocal: Optional[sessionmaker] = None
_cached_db_path: Optional[Path] = None


def get_engine(db_path: Path | None = None) -> Engine:
    global _engine, _SessionLocal, _cached_db_path
    path = (db_path or DEFAULT_DB_PATH).resolve()

    if _engine is not None and _cached_db_path == path:
        return _engine

    path.parent.mkdir(parents=True, exist_ok=True)
    url = f"sqlite:///{path}"
    _engine = create_engine(url, future=True)
    _SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False, future=True)
    _cached_db_path = path
    return _engine


def get_session(db_path: Path | None = None) -> Session:
    get_engine(db_path)
    assert _SessionLocal is not None
    return _SessionLocal()


def init_db(db_path: Path | None = None) -> None:
    engine = get_engine(db_path)
    Base.metadata.create_all(engine)

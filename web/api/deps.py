from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from db.repository import TransactionRepository

ROOT = Path(__file__).resolve().parents[2]
STATEMENTS_DIR = ROOT / "statements"


def get_repository() -> Generator[TransactionRepository, None, None]:
    repo = TransactionRepository.from_path()
    try:
        yield repo
    finally:
        repo.session.close()

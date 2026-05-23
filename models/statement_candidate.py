from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Optional


@dataclass(frozen=True)
class StatementCandidate:
    path: Path
    bank: str
    account_number: str
    period_start: Optional[date] = None
    period_end: Optional[date] = None
    parser_name: Optional[str] = None
    format_priority: int = 0

    @property
    def has_parser(self) -> bool:
        return self.parser_name is not None

    @property
    def statement_key(self) -> str:
        start = self.period_start.isoformat() if self.period_start else "?"
        end = self.period_end.isoformat() if self.period_end else "?"
        bank_slug = self.bank.strip().lower().replace(" ", "_")
        return f"{bank_slug}|{self.account_number}|{start}|{end}"

    @property
    def filename_stem(self) -> str:
        return self.path.stem.lower()


def format_priority_for(path: Path) -> int:
    suffix = path.suffix.lower()
    return {
        ".csv": 100,
        ".xlsx": 90,
        ".xls": 90,
        ".pdf": 50,
    }.get(suffix, 0)

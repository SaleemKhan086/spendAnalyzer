from __future__ import annotations

from pathlib import Path
from typing import Protocol

from models.transaction import ParsedStatement


class StatementParser(Protocol):
    """Common interface for bank/card statement parsers."""

    name: str

    def can_parse(self, path: Path) -> bool:
        ...

    def parse(self, path: Path) -> ParsedStatement:
        ...

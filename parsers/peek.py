from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path
from typing import Optional

import pdfplumber

from models.statement_candidate import StatementCandidate, format_priority_for
from parsers.registry import detect_parser

_PNB_ACCOUNT = re.compile(r"Account Statement For Account:\s*(\d+)", re.IGNORECASE)
_PNB_PERIOD = re.compile(
    r"Statement Period\s*:.*?(\d{2}/\d{2}/\d{4}).*?to.*?(\d{2}/\d{2}/\d{4})",
    re.IGNORECASE | re.DOTALL,
)
_HDFC_ACCOUNT = re.compile(r"Account No\s*:\s*(\d+)", re.IGNORECASE)
_HDFC_PERIOD = re.compile(
    r"Statement From\s*:\s*(\d{2}/\d{2}/\d{4})\s+To\s*:\s*(\d{2}/\d{2}/\d{4})",
    re.IGNORECASE,
)
_PERIOD_FMT = "%d/%m/%Y"
_STATEMENT_EXTENSIONS = {".csv", ".xls", ".xlsx", ".pdf"}


def peek_statement_file(path: Path) -> Optional[StatementCandidate]:
    path = path.resolve()
    if not path.is_file() or path.suffix.lower() not in _STATEMENT_EXTENSIONS:
        return None

    parser = detect_parser(path)
    if parser is not None:
        peek_fn = getattr(parser, "peek", None)
        if callable(peek_fn):
            return peek_fn(path)

    if path.suffix.lower() == ".pdf":
        return _peek_generic_bank_pdf(path)
    return None


def _peek_generic_bank_pdf(path: Path) -> Optional[StatementCandidate]:
    try:
        with pdfplumber.open(path) as pdf:
            sample = (pdf.pages[0].extract_text() or "")[:8000]
    except Exception:
        return None

    upper = sample.upper()
    if "UPITransactionID:" in sample and "TRANSACTION STATEMENT" in upper:
        return None

    if "HDFC BANK CREDIT CARDS" in upper:
        return None

    if "HDFC BANK" in upper:
        return _candidate_from_regex(
            path,
            bank="HDFC",
            account_pattern=_HDFC_ACCOUNT,
            period_pattern=_HDFC_PERIOD,
            text=sample,
        )

    if "PUNB" in upper or "ACCOUNT STATEMENT FOR ACCOUNT" in upper:
        return _candidate_from_regex(
            path,
            bank="PNB",
            account_pattern=_PNB_ACCOUNT,
            period_pattern=_PNB_PERIOD,
            text=sample,
        )

    return None


def _candidate_from_regex(
    path: Path,
    *,
    bank: str,
    account_pattern: re.Pattern[str],
    period_pattern: re.Pattern[str],
    text: str,
) -> Optional[StatementCandidate]:
    account_match = account_pattern.search(text)
    if not account_match:
        return None

    period_start: Optional[date] = None
    period_end: Optional[date] = None
    period_match = period_pattern.search(text.replace("\n", " "))
    if period_match:
        period_start = datetime.strptime(period_match.group(1), _PERIOD_FMT).date()
        period_end = datetime.strptime(period_match.group(2), _PERIOD_FMT).date()

    return StatementCandidate(
        path=path,
        bank=bank,
        account_number=account_match.group(1),
        period_start=period_start,
        period_end=period_end,
        parser_name=None,
        format_priority=format_priority_for(path),
    )

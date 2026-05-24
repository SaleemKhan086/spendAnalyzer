from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Optional

from models.statement_candidate import StatementCandidate
from services.statement_selection import select_statements_to_import


def _candidate(
    name: str,
    bank: str,
    account: str,
    *,
    parser: Optional[str],
    priority: int,
    period_start: Optional[date] = date(2026, 2, 1),
    period_end: Optional[date] = date(2026, 4, 30),
) -> StatementCandidate:
    return StatementCandidate(
        path=Path(name),
        bank=bank,
        account_number=account,
        period_start=period_start,
        period_end=period_end,
        parser_name=parser,
        format_priority=priority,
    )


def test_prefers_csv_over_pdf_for_same_pnb_statement():
    csv_file = _candidate("pnb.csv", "PNB", "1234567890123", parser="pnb_csv", priority=100)
    pdf_file = _candidate("pnb.pdf", "PNB", "1234567890123", parser=None, priority=50)

    result = select_statements_to_import([csv_file, pdf_file])

    assert len(result.to_import) == 1
    assert result.to_import[0].path.name == "pnb.csv"
    assert len(result.skipped_duplicate) == 1
    assert result.skipped_duplicate[0][0].name == "pnb.pdf"


def test_imports_all_unique_statements():
    files = [
        _candidate("pnb.csv", "PNB", "111", parser="pnb_csv", priority=100),
        _candidate("hdfc.xls", "HDFC", "222", parser="hdfc_excel", priority=90),
        _candidate("gpay.pdf", "Google Pay", "9800000001", parser="gpay_pdf", priority=50),
    ]
    result = select_statements_to_import(files)
    assert len(result.to_import) == 3


def test_skips_unparsed_pdf_when_no_structured_alternative():
    pdf_only = _candidate("unknown.pdf", "PNB", "333", parser=None, priority=50)
    result = select_statements_to_import([pdf_only])
    assert result.to_import == []
    assert len(result.skipped_no_parser) == 1

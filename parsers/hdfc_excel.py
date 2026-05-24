from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import pandas as pd

from models.statement_candidate import StatementCandidate, format_priority_for
from models.transaction import AccountInfo, ParsedStatement, Transaction
from parsers.common import (
    build_transaction,
    header_index,
    is_skippable_row,
    normalize_header,
    parse_statement_date,
    withdrawal_deposit_to_amount,
)
from utils.amounts import parse_indian_amount

_ACCOUNT_NO = re.compile(r"Account No\s*:\s*(\d+)", re.IGNORECASE)
_IFSC = re.compile(r"IFSC\s*:\s*([A-Z0-9]+)", re.IGNORECASE)
_PERIOD = re.compile(
    r"Statement From\s*:\s*(\d{2}/\d{2}/\d{4})\s+To\s*:\s*(\d{2}/\d{2}/\d{4})",
    re.IGNORECASE,
)
_PERIOD_FMT = "%d/%m/%Y"
_HOLDER_PREFIX = re.compile(r"^(?:MR\.|MRS\.|MS\.|DR\.)\s+", re.IGNORECASE)


class HdfcExcelParser:
    name = "hdfc_excel"

    def can_parse(self, path: Path) -> bool:
        if path.suffix.lower() not in {".xls", ".xlsx", ".xlsm"}:
            return False
        try:
            sample = pd.read_excel(path, header=None, nrows=8)
            text = sample.to_string().upper()
        except Exception:
            return False
        return "HDFC BANK" in text

    def parse(self, path: Path) -> ParsedStatement:
        frame = pd.read_excel(path, header=None)
        rows = [[_cell(value) for value in row] for row in frame.values.tolist()]
        account = _parse_account_metadata(rows)
        header_idx, columns = _find_transaction_header(rows)
        transactions: list[Transaction] = []

        for row in rows[header_idx + 1 :]:
            tx = _parse_transaction_row(row, columns, account.account_number)
            if tx is not None:
                transactions.append(tx)

        return ParsedStatement(
            account=account,
            transactions=transactions,
            source_file=path.name,
            parsed_at=datetime.utcnow(),
        )

    def peek(self, path: Path) -> StatementCandidate:
        frame = pd.read_excel(path, header=None, nrows=22)
        rows = [[_cell(value) for value in row] for row in frame.values.tolist()]
        account = _parse_account_metadata(rows)
        return StatementCandidate(
            path=path.resolve(),
            bank=account.bank,
            account_number=account.account_number,
            period_start=account.period_start,
            period_end=account.period_end,
            parser_name=self.name,
            format_priority=format_priority_for(path),
        )


def can_parse_hdfc_excel(path: Path) -> bool:
    return HdfcExcelParser().can_parse(path)


def parse_hdfc_excel(path: Path) -> ParsedStatement:
    return HdfcExcelParser().parse(path)


def _cell(value: Any) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    return str(value).strip()


def _row_text(row: list[str]) -> str:
    return " ".join(cell for cell in row if cell)


def _parse_account_metadata(rows: list[list[str]]) -> AccountInfo:
    account_number = ""
    account_name: Optional[str] = None
    ifsc: Optional[str] = None
    period_start = None
    period_end = None

    for row in rows[:22]:
        text = _row_text(row)
        if not account_number:
            match = _ACCOUNT_NO.search(text)
            if match:
                account_number = match.group(1)
        if not ifsc:
            match = _IFSC.search(text)
            if match:
                ifsc = match.group(1)
        if period_start is None:
            match = _PERIOD.search(text)
            if match:
                period_start = datetime.strptime(match.group(1), _PERIOD_FMT).date()
                period_end = datetime.strptime(match.group(2), _PERIOD_FMT).date()
        if account_name is None and row and row[0]:
            first = row[0].strip()
            if _HOLDER_PREFIX.match(first) and "HDFC" not in first.upper():
                account_name = _HOLDER_PREFIX.sub("", first).strip()

    if not account_number:
        raise ValueError("Could not find account number in HDFC statement header")

    return AccountInfo(
        account_number=account_number,
        account_name=account_name,
        bank="HDFC",
        ifsc=ifsc,
        period_start=period_start,
        period_end=period_end,
        source="bank",
    )


def _find_transaction_header(rows: list[list[str]]) -> tuple[int, dict[str, int]]:
    for idx, row in enumerate(rows):
        headers = [normalize_header(cell) for cell in row]
        if "date" in headers and "narration" in headers:
            columns = {
                "date": headers.index("date"),
                "narration": headers.index("narration"),
                "ref": header_index(headers, "chq./ref.no.", "chq/ref.no.", "chq. ref.no.") or 2,
                "value_dt": header_index(headers, "value dt", "value date"),
                "withdrawal": header_index(headers, "withdrawal amt.", "withdrawal"),
                "deposit": header_index(headers, "deposit amt.", "deposit"),
                "balance": header_index(headers, "closing balance", "balance"),
            }
            if columns["withdrawal"] is None or columns["deposit"] is None:
                raise ValueError("HDFC header missing withdrawal/deposit columns")
            return idx, columns

    raise ValueError("Could not find transaction table header in HDFC Excel file")


def _parse_transaction_row(
    row: list[str],
    columns: dict[str, Optional[int]],
    account_number: str,
) -> Optional[Transaction]:
    def col(key: str) -> str:
        index = columns.get(key)
        if index is None or index >= len(row):
            return ""
        return row[index]

    date_raw = col("date")
    narration = col("narration")
    if is_skippable_row(date_raw, narration):
        return None

    tx_date = parse_statement_date(date_raw)
    if tx_date is None:
        return None

    withdrawal = parse_indian_amount(col("withdrawal"))
    deposit = parse_indian_amount(col("deposit"))
    parsed_amount = withdrawal_deposit_to_amount(withdrawal, deposit)
    if parsed_amount is None:
        return None

    amount, tx_type = parsed_amount
    balance = parse_indian_amount(col("balance"))
    ref = col("ref") or None

    return build_transaction(
        tx_date=tx_date,
        description=narration,
        amount=amount,
        tx_type=tx_type,
        account_number=account_number,
        balance=balance,
        cheque_number=ref,
        raw_row=row,
    )

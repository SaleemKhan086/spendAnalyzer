from __future__ import annotations

import csv
import re
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from models.statement_candidate import StatementCandidate, format_priority_for
from models.transaction import AccountInfo, ParsedStatement, Transaction
from parsers.common import build_transaction, parse_statement_date, withdrawal_deposit_to_amount
from utils.amounts import parse_indian_amount

_ACCOUNT_LINE = re.compile(r"Account Statement For Account:\s*(\d+)", re.IGNORECASE)
_IFSC_LINE = re.compile(r"IFSC Code:[\s,]*([A-Z]{4}0[A-Z0-9]{6})", re.IGNORECASE)
_ACCOUNT_NAME = re.compile(r"Account Name\s*:\s*,*,\s*(.+?)(?:,|$)", re.IGNORECASE)
_PERIOD_LINE = re.compile(
    r"Statement Period\s*:\s*,*,\s*(\d{2}/\d{2}/\d{4})\s*,\s*to\s*,\s*(\d{2}/\d{2}/\d{4})",
    re.IGNORECASE,
)
_DATE_FMT = "%d/%m/%Y"
_FOOTER_MARKERS = (
    "unless constituent notifies",
    "computer generated",
    "abbreviations are as under",
    "page no -",
)


class PnbCsvParser:
    name = "pnb_csv"

    def can_parse(self, path: Path) -> bool:
        return can_parse_pnb_csv(path)

    def parse(self, path: Path) -> ParsedStatement:
        return parse_pnb_csv(path)

    def peek(self, path: Path) -> StatementCandidate:
        rows = _read_rows(path)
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


def can_parse_pnb_csv(path: Path) -> bool:
    if path.suffix.lower() != ".csv":
        return False
    try:
        with path.open(newline="", encoding="utf-8-sig") as handle:
            sample = "".join(handle.readline() for _ in range(25))
    except OSError:
        return False
    upper = sample.upper()
    if "HDFC BANK" in upper:
        return False
    return "PUNB" in upper or "Transaction Date" in sample


def parse_pnb_csv(path: Path) -> ParsedStatement:
    rows = _read_rows(path)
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


def _read_rows(path: Path) -> list[list[str]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.reader(handle))


def _row_text(row: list[str]) -> str:
    return ",".join(row).strip()


def _parse_account_metadata(rows: list[list[str]]) -> AccountInfo:
    account_number = ""
    account_name: Optional[str] = None
    ifsc: Optional[str] = None
    period_start: Optional[date] = None
    period_end: Optional[date] = None

    for row in rows[:25]:
        text = _row_text(row)
        if not account_number:
            match = _ACCOUNT_LINE.search(text)
            if match:
                account_number = match.group(1)
        if not ifsc:
            match = _IFSC_LINE.search(text)
            if match:
                ifsc = match.group(1).strip()
        if not account_name:
            match = _ACCOUNT_NAME.search(text)
            if match:
                account_name = match.group(1).strip()
        if period_start is None:
            match = _PERIOD_LINE.search(text)
            if match:
                period_start = datetime.strptime(match.group(1), _DATE_FMT).date()
                period_end = datetime.strptime(match.group(2), _DATE_FMT).date()

    if not account_number:
        raise ValueError("Could not find account number in PNB statement header")

    return AccountInfo(
        account_number=account_number,
        account_name=account_name,
        bank="PNB",
        ifsc=ifsc,
        period_start=period_start,
        period_end=period_end,
        source="bank",
    )


def _find_transaction_header(rows: list[list[str]]) -> tuple[int, dict[str, int]]:
    for idx, row in enumerate(rows):
        normalized = [cell.strip().lower() for cell in row]
        if "transaction date" in normalized and "narration" in normalized:
            columns = {
                "date": normalized.index("transaction date"),
                "cheque": _index_or_none(normalized, "cheque number"),
                "withdrawal": _index_or_none(normalized, "withdrawal"),
                "deposit": _index_or_none(normalized, "deposit"),
                "balance": _index_or_none(normalized, "balance"),
                "narration": normalized.index("narration"),
            }
            if columns["withdrawal"] is None or columns["deposit"] is None:
                raise ValueError("PNB header missing withdrawal/deposit columns")
            return idx, columns

    raise ValueError("Could not find transaction table header in PNB CSV")


def _index_or_none(values: list[str], target: str) -> Optional[int]:
    try:
        return values.index(target)
    except ValueError:
        return None


def _cell(row: list[str], index: Optional[int]) -> str:
    if index is None or index >= len(row):
        return ""
    return row[index].strip()


def _parse_transaction_row(
    row: list[str],
    columns: dict[str, int | None],
    account_number: str,
) -> Optional[Transaction]:
    text = _row_text(row).lower()
    if any(marker in text for marker in _FOOTER_MARKERS):
        return None

    date_raw = _cell(row, columns["date"])
    tx_date = parse_statement_date(date_raw)
    if tx_date is None:
        return None

    withdrawal = parse_indian_amount(_cell(row, columns["withdrawal"]))
    deposit = parse_indian_amount(_cell(row, columns["deposit"]))
    narration = _cell(row, columns["narration"])
    balance = parse_indian_amount(_cell(row, columns["balance"]))
    cheque = _cell(row, columns["cheque"]) or None

    if not narration and withdrawal is None and deposit is None:
        return None

    parsed_amount = withdrawal_deposit_to_amount(withdrawal, deposit)
    if parsed_amount is None:
        return None

    amount, tx_type = parsed_amount
    return build_transaction(
        tx_date=tx_date,
        description=narration,
        amount=amount,
        tx_type=tx_type,
        account_number=account_number,
        balance=balance,
        cheque_number=cheque,
        raw_row=row,
    )

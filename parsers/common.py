from __future__ import annotations

import json
import re
from datetime import date, datetime
from decimal import Decimal
from typing import Iterable, Optional

from models.transaction import Transaction, TransactionSource, TransactionType
from utils.amounts import parse_indian_amount
from utils.transaction_id import make_transaction_id

_DATE_FORMATS = ("%d/%m/%Y", "%d/%m/%y", "%d-%m-%Y", "%d-%m-%y")
_SEPARATOR_ROW = re.compile(r"^\*+$")
_DATE_LIKE = re.compile(r"^\d{1,2}[/-]\d{1,2}[/-]\d{2,4}$")


def parse_statement_date(value: str) -> Optional[date]:
    text = str(value).strip()
    if not text or not _DATE_LIKE.match(text):
        return None
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def withdrawal_deposit_to_amount(
    withdrawal: Optional[Decimal],
    deposit: Optional[Decimal],
) -> Optional[tuple[Decimal, TransactionType]]:
    if withdrawal is not None and withdrawal > 0:
        return (-withdrawal, "debit")
    if deposit is not None and deposit > 0:
        return (deposit, "credit")
    return None


def is_skippable_row(date_value: str, narration: str = "") -> bool:
    text = date_value.strip()
    if not text:
        return True
    if _SEPARATOR_ROW.match(text):
        return True
    lowered = (narration or "").lower()
    if "statement summary" in lowered or "end of statement" in lowered:
        return True
    return False


def build_transaction(
    *,
    tx_date: date,
    description: str,
    amount: Decimal,
    tx_type: TransactionType,
    account_number: str,
    source: TransactionSource = "bank",
    balance: Optional[Decimal] = None,
    cheque_number: Optional[str] = None,
    raw_row: Optional[Iterable] = None,
    id_description: Optional[str] = None,
) -> Transaction:
    narration = description or "(no narration)"
    id_source = id_description or narration
    return Transaction(
        id=make_transaction_id(tx_date, amount, id_source, account_number),
        date=tx_date,
        description=narration,
        amount=amount,
        type=tx_type,
        account=account_number,
        source=source,
        balance=balance,
        cheque_number=cheque_number,
        raw=json.dumps(list(raw_row), ensure_ascii=False, default=str) if raw_row is not None else None,
    )


def normalize_header(value: object) -> str:
    return str(value or "").strip().lower()


def beautify_merchant(name: str) -> str:
    """Turn PDF concatenated names like ZerodhaBrokingLtd into readable text."""
    text = name.strip()
    if not text:
        return text
    text = text.replace("_", " ")
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    text = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", text)
    return re.sub(r"\s+", " ", text).strip()


def header_index(headers: list[str], *candidates: str) -> Optional[int]:
    for candidate in candidates:
        key = candidate.lower()
        if key in headers:
            return headers.index(key)
    return None

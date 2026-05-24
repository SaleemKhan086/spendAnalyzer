from __future__ import annotations

import calendar
import hashlib
import re
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Optional

import pdfplumber

from models.statement_candidate import StatementCandidate, format_priority_for
from models.transaction import AccountInfo, ParsedStatement, Transaction
from parsers.common import build_transaction
from utils.amounts import parse_indian_amount

_DATE_FMT = "%d-%b-%Y"
_HOLDER = re.compile(r"Primary Card Holder Name\s*:\s*(.+)", re.IGNORECASE)
_PERIOD = re.compile(
    r"period from\s+([A-Za-z]+)-(\d{2})\s+to\s+([A-Za-z]+)-(\d{2})",
    re.IGNORECASE,
)
_MONTHS = {
    "JAN": 1,
    "FEB": 2,
    "MAR": 3,
    "APR": 4,
    "MAY": 5,
    "JUN": 6,
    "JUL": 7,
    "AUG": 8,
    "SEP": 9,
    "OCT": 10,
    "NOV": 11,
    "DEC": 12,
}
class HdfcCreditCardPdfParser:
    name = "hdfc_credit_card_pdf"

    def can_parse(self, path: Path) -> bool:
        if path.suffix.lower() != ".pdf":
            return False
        try:
            with pdfplumber.open(path) as pdf:
                sample = ""
                for page in pdf.pages[:2]:
                    sample += page.extract_text() or ""
                sample = sample[:8000]
        except Exception:
            return False
        upper = sample.upper()
        if "UPITRANSACTIONID:" in upper:
            return False
        return (
            "HDFC BANK CREDIT CARDS" in upper
            and "TRANSACTION DETAILS" in upper
            and "DR/CR" in upper
        )

    def peek(self, path: Path) -> StatementCandidate:
        metadata = _read_metadata(path)
        return StatementCandidate(
            path=path.resolve(),
            bank="HDFC Credit Card",
            account_number=metadata["peek_key"],
            period_start=metadata["period_start"],
            period_end=metadata["period_end"],
            parser_name=self.name,
            format_priority=format_priority_for(path),
        )

    def parse(self, path: Path) -> ParsedStatement:
        statements = self.parse_all(path)
        if len(statements) == 1:
            return statements[0]
        merged = statements[0]
        for extra in statements[1:]:
            merged.transactions.extend(extra.transactions)
        return merged

    def parse_all(self, path: Path) -> list[ParsedStatement]:
        metadata = _read_metadata(path)
        rows = _extract_transaction_rows(path)
        by_card: dict[str, list[Transaction]] = {}

        seen_ids: set[str] = set()
        for row in rows:
            tx = _row_to_transaction(row, metadata["holder"])
            if tx is None or tx.id in seen_ids:
                continue
            seen_ids.add(tx.id)
            by_card.setdefault(tx.account, []).append(tx)

        statements: list[ParsedStatement] = []
        for index, (card_number, transactions) in enumerate(sorted(by_card.items()), start=1):
            statements.append(
                ParsedStatement(
                    account=AccountInfo(
                        account_number=card_number,
                        account_name=_card_display_name(index),
                        bank="HDFC Credit Card",
                        period_start=metadata["period_start"],
                        period_end=metadata["period_end"],
                        source="credit_card",
                    ),
                    transactions=transactions,
                    source_file=path.name,
                    parsed_at=datetime.utcnow(),
                )
            )
        return statements


def can_parse_hdfc_credit_card_pdf(path: Path) -> bool:
    return HdfcCreditCardPdfParser().can_parse(path)


def parse_hdfc_credit_card_pdf(path: Path) -> ParsedStatement:
    return HdfcCreditCardPdfParser().parse(path)


def parse_all_hdfc_credit_card_pdf(path: Path) -> list[ParsedStatement]:
    return HdfcCreditCardPdfParser().parse_all(path)


def _read_metadata(path: Path) -> dict:
    with pdfplumber.open(path) as pdf:
        text = pdf.pages[0].extract_text() or ""

    holder = "Cardholder"
    match = _HOLDER.search(text)
    if match:
        holder = match.group(1).strip()

    period_start: Optional[date] = None
    period_end: Optional[date] = None
    period_match = _PERIOD.search(text.replace("\n", " "))
    if period_match:
        period_start = _month_year_to_date(period_match.group(1), period_match.group(2), end=False)
        period_end = _month_year_to_date(period_match.group(3), period_match.group(4), end=True)

    peek_key = f"year-end-{holder.lower().replace(' ', '-')}"
    if period_start and period_end:
        peek_key = f"{peek_key}-{period_start.isoformat()}-{period_end.isoformat()}"

    return {
        "holder": holder,
        "period_start": period_start,
        "period_end": period_end,
        "peek_key": peek_key,
    }


def _month_year_to_date(month_text: str, year_suffix: str, *, end: bool) -> date:
    token = month_text.strip().upper()[:3]
    month = _MONTHS[token]
    year = 2000 + int(year_suffix)
    if end:
        last_day = calendar.monthrange(year, month)[1]
        return date(year, month, last_day)
    return date(year, month, 1)


def _extract_transaction_rows(path: Path) -> list[list[str]]:
    rows: list[list[str]] = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            for table in page.extract_tables():
                for row in table:
                    if not row or len(row) < 5:
                        continue
                    date_cell = str(row[0] or "").strip()
                    if re.match(r"\d{2}-[A-Za-z]{3}-\d{4}", date_cell):
                        rows.append([str(cell or "").strip() for cell in row[:5]])
    return rows


def _row_to_transaction(row: list[str], holder: str) -> Optional[Transaction]:
    date_raw, description, amount_raw, dr_cr, card_raw = row
    try:
        tx_date = datetime.strptime(date_raw, _DATE_FMT).date()
    except ValueError:
        return None

    amount_value = parse_indian_amount(amount_raw)
    if amount_value is None:
        return None

    dr_cr = dr_cr.upper()
    if dr_cr == "DR":
        amount = -amount_value
        tx_type = "debit"
    elif dr_cr == "CR":
        amount = amount_value
        tx_type = "credit"
    else:
        return None

    card_number = normalize_card_number(card_raw)
    narration = _clean_cc_description(description)

    return build_transaction(
        tx_date=tx_date,
        description=narration,
        amount=amount,
        tx_type=tx_type,
        account_number=card_number,
        source="credit_card",
        raw_row=row,
        id_description=description,
    )


def normalize_card_number(raw: str) -> str:
    """Return a stable anonymized id for a masked card number (no PAN stored)."""
    text = raw.strip().upper()
    if not text:
        return "hdfc-cc-unknown"
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
    return f"hdfc-cc-{digest}"


def _clean_cc_description(description: str) -> str:
    text = description.strip()
    if text.upper().startswith("UPI-"):
        text = text[4:].strip()
    return text


def _card_display_name(index: int) -> str:
    return f"HDFC Credit Card {index}"

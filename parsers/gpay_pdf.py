from __future__ import annotations

import json
import re
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Optional

import pdfplumber

from models.statement_candidate import StatementCandidate, format_priority_for
from models.transaction import AccountInfo, ParsedStatement, Transaction, TransactionType
from parsers.common import beautify_merchant
from utils.amounts import parse_indian_amount
from utils.transaction_id import make_upi_transaction_id

_GPay_DATE_FMT = "%d%b,%Y"
_TX_RE = re.compile(
    r"(?P<date>\d{2}(?P<mon>[A-Za-z]{3}),?\d{4})\s+"
    r"(?P<kind>Paidto|Receivedfrom|Top-upto)"
    r"(?P<merchant>.+?)\s+"
    r"(?P<amount>₹[\d,]+(?:\.\d+)?)\s*"
    r"(?P<time>\d{1,2}:\d{2}(?:AM|PM))\s+"
    r"UPITransactionID:(?P<upi_id>\d+)\s+"
    r"(?P<payment>Paidby[^\n]+|Paidto[^\n]+)",
    re.MULTILINE,
)
_PHONE_EMAIL = re.compile(
    r"^(\d{10}),\s*([^\n]+@[^\n]+)",
    re.MULTILINE,
)
_PERIOD = re.compile(
    r"Transactionstatementperiod\s+Sent\s+Received\s+"
    r"(\d{2})([A-Za-z]+)(\d{4})-(\d{2})([A-Za-z]+)(\d{4})",
    re.IGNORECASE,
)
_PERIOD_FILE = re.compile(
    r"gpay_statement_(\d{8})_(\d{8})",
    re.IGNORECASE,
)
_NOISE = re.compile(
    r"(?:Page\d+of\d+|Transaction statement|Date&time Transactiondetails Amount|"
    r"Note:Thisstatement.*?Google Account.*?)",
    re.DOTALL | re.IGNORECASE,
)


class GpayPdfParser:
    name = "gpay_pdf"

    def can_parse(self, path: Path) -> bool:
        if path.suffix.lower() != ".pdf":
            return False
        name_hint = "gpay" in path.name.lower() or "google" in path.name.lower()
        try:
            with pdfplumber.open(path) as pdf:
                sample = (pdf.pages[0].extract_text() or "")[:4000]
        except Exception:
            return False
        if "UPITransactionID:" in sample and "Transaction statement" in sample:
            return True
        return name_hint and "UPITransactionID:" in sample

    def parse(self, path: Path) -> ParsedStatement:
        text = _extract_text(path)
        account = _parse_account_metadata(text, path)
        transactions = _parse_transactions(text, account.account_number)
        return ParsedStatement(
            account=account,
            transactions=transactions,
            source_file=path.name,
            parsed_at=datetime.utcnow(),
        )

    def peek(self, path: Path) -> StatementCandidate:
        with pdfplumber.open(path) as pdf:
            text = pdf.pages[0].extract_text() or ""
        account = _parse_account_metadata(text, path)
        return StatementCandidate(
            path=path.resolve(),
            bank=account.bank,
            account_number=account.account_number,
            period_start=account.period_start,
            period_end=account.period_end,
            parser_name=self.name,
            format_priority=format_priority_for(path),
        )


def can_parse_gpay_pdf(path: Path) -> bool:
    return GpayPdfParser().can_parse(path)


def parse_gpay_pdf(path: Path) -> ParsedStatement:
    return GpayPdfParser().parse(path)


def _extract_text(path: Path) -> str:
    parts: list[str] = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            parts.append(page.extract_text() or "")
    text = "\n".join(parts)
    return _NOISE.sub("", text)


def _parse_account_metadata(text: str, path: Path) -> AccountInfo:
    phone = ""
    email: Optional[str] = None
    period_start: Optional[date] = None
    period_end: Optional[date] = None

    match = _PHONE_EMAIL.search(text)
    if match:
        phone = match.group(1)
        email = match.group(2).strip()

    period_match = _PERIOD.search(text.replace(" ", ""))
    if period_match:
        period_start = _parse_gpay_date(
            period_match.group(1),
            period_match.group(2),
            period_match.group(3),
        )
        period_end = _parse_gpay_date(
            period_match.group(4),
            period_match.group(5),
            period_match.group(6),
        )
    else:
        file_match = _PERIOD_FILE.search(path.name)
        if file_match:
            period_start = datetime.strptime(file_match.group(1), "%Y%m%d").date()
            period_end = datetime.strptime(file_match.group(2), "%Y%m%d").date()

    if not phone:
        raise ValueError("Could not find phone number in Google Pay statement header")

    return AccountInfo(
        account_number=phone,
        account_name=email,
        bank="Google Pay",
        period_start=period_start,
        period_end=period_end,
        source="gpay",
    )


def _parse_gpay_date(day: str, month: str, year: str) -> date:
    normalized = f"{day}{month[:3].title()},{year}"
    return datetime.strptime(normalized, _GPay_DATE_FMT).date()


def _parse_transactions(text: str, account_number: str) -> list[Transaction]:
    transactions: list[Transaction] = []
    for match in _TX_RE.finditer(text):
        tx = _match_to_transaction(match, account_number)
        if tx is not None:
            transactions.append(tx)
    return transactions


def _match_to_transaction(match: re.Match[str], account_number: str) -> Optional[Transaction]:
    upi_id = match.group("upi_id")
    kind = match.group("kind")
    merchant = beautify_merchant(match.group("merchant"))
    amount_raw = match.group("amount").replace("₹", "")
    amount_value = parse_indian_amount(amount_raw)
    if amount_value is None:
        return None

    tx_date = datetime.strptime(match.group("date"), _GPay_DATE_FMT).date()
    tx_type, signed_amount, description = _classify_transaction(kind, merchant, amount_value)

    payment = match.group("payment")
    tags = json.dumps(
        {
            "upi_id": upi_id,
            "kind": kind,
            "time": match.group("time"),
            "payment": payment,
        },
        ensure_ascii=False,
    )

    return Transaction(
        id=make_upi_transaction_id(upi_id),
        date=tx_date,
        description=description,
        amount=signed_amount,
        type=tx_type,
        account=account_number,
        source="gpay",
        tags=tags,
        cheque_number=upi_id,
        raw=match.group(0),
    )


def _classify_transaction(
    kind: str,
    merchant: str,
    amount: Decimal,
) -> tuple[TransactionType, Decimal, str]:
    if kind == "Receivedfrom":
        return "credit", amount, f"Received from {merchant}"
    if kind == "Top-upto":
        return "debit", -amount, f"Top-up to {merchant}"
    return "debit", -amount, f"Paid to {merchant}"

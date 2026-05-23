from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Optional

TransactionType = Literal["debit", "credit"]
TransactionSource = Literal["bank", "credit_card", "gpay"]


@dataclass(frozen=True)
class AccountInfo:
    account_number: str
    account_name: Optional[str] = None
    bank: str = "PNB"
    ifsc: Optional[str] = None
    period_start: Optional[date] = None
    period_end: Optional[date] = None
    source: TransactionSource = "bank"


@dataclass
class Transaction:
    id: str
    date: date
    description: str
    amount: Decimal
    type: TransactionType
    account: str
    source: TransactionSource
    category: Optional[str] = None
    category_source: Optional[str] = None
    tags: Optional[str] = None
    raw: Optional[str] = None
    balance: Optional[Decimal] = None
    cheque_number: Optional[str] = None

    @property
    def is_outflow(self) -> bool:
        return self.amount < 0


@dataclass
class ParsedStatement:
    account: AccountInfo
    transactions: list[Transaction] = field(default_factory=list)
    source_file: str = ""
    parsed_at: datetime = field(default_factory=datetime.utcnow)

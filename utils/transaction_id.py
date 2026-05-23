from __future__ import annotations

import hashlib
import re
from datetime import date
from decimal import Decimal


def normalize_description(description: str) -> str:
    text = description.strip().lower()
    text = re.sub(r"\s+", " ", text)
    return text


def make_transaction_id(
    tx_date: date,
    amount: Decimal,
    description: str,
    account: str,
) -> str:
    normalized_amount = format(amount, "f")
    payload = "|".join(
        [
            tx_date.isoformat(),
            normalized_amount,
            normalize_description(description),
            account.strip(),
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


def make_upi_transaction_id(upi_id: str, provider: str = "gpay") -> str:
    """Stable id from UPI reference (matches across GPay and bank narrations)."""
    payload = f"{provider}|{upi_id.strip()}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]

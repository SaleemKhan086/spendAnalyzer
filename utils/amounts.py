from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Optional

_BALANCE_SUFFIX = re.compile(r"\s*Cr\.?\s*$", re.IGNORECASE)
_NON_NUMERIC = re.compile(r"[^\d.\-]")


def parse_indian_amount(value: Optional[str]) -> Optional[Decimal]:
    """Parse amounts like `7,000.00`, `16,851.19 Cr.`, or empty strings."""
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() in {"-", "na", "n/a"}:
        return None

    text = _BALANCE_SUFFIX.sub("", text)
    text = text.replace(",", "")
    text = _NON_NUMERIC.sub("", text)
    if not text or text in {".", "-"}:
        return None

    try:
        return Decimal(text)
    except InvalidOperation:
        return None

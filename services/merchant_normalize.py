from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Callable, Optional

import yaml

_CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "merchant_aliases.yaml"

# Payment rail / bank tokens often embedded in UPI narrations
_BANK_CODES = frozenset(
    {
        "AIRP",
        "YESB",
        "HDFC",
        "SBIN",
        "PNB",
        "UTIB",
        "ICIC",
        "CNRB",
        "HSBC",
        "PUNB",
        "AXIS",
        "KKBK",
        "IDFB",
        "BARB",
        "IBKL",
        "UCBA",
        "INDB",
        "FDRL",
        "SCBL",
        "RATN",
        "PYTM",
        "JIOP",
        "AUBL",
        "CSBK",
        "KVBL",
        "TMBL",
        "DBSS",
        "NSPB",
        "SRCB",
        "APGB",
        "ESFB",
        "FSFB",
        "HSBC",
        "IDIB",
        "KVBL",
        "MAHB",
        "ORBC",
        "PSIB",
        "RBIS",
        "SDCB",
        "SVCB",
        "SYNB",
        "UBIN",
        "UTIB",
        "VIJB",
        "YESB",
    }
)

_UPI_PREFIX = re.compile(r"^UPI/(?:DR|CR)/\d+/(.+)$", re.IGNORECASE)
_ACH = re.compile(r"^ACH/(?:DR-|CR-|C-)?\s*(.+?)(?:/\d+)?$", re.IGNORECASE)
_ACH_SPACE = re.compile(r"^ACH\s+(?:C-|DR-|CR-)?\s*(.+)$", re.IGNORECASE)
_INTEREST_PAID = re.compile(r"^INTEREST\s+PAID\b", re.IGNORECASE)
_NEFT_IN = re.compile(r"^NEFT_IN:.+?/([^/]+)\s*$", re.IGNORECASE)
_NEFT_DR = re.compile(r"^NEFT\s+DR-.+?/([^/]+)(?:/|$)", re.IGNORECASE)
_ATW = re.compile(r"^ATW-.+?-([A-Za-z0-9\s]+)$", re.IGNORECASE)
_BILLPAY = re.compile(r"^IB\s+BILLPAY\s+DR-.+?-(\d+X?\d*)$", re.IGNORECASE)
_SMS_CHARGE = re.compile(r"^SMS\s+CHRG\b", re.IGNORECASE)
_INTEREST = re.compile(r":Int\.Pd:", re.IGNORECASE)
_RD_INSTALLMENT = re.compile(r"RD\s+INSTALLMENT", re.IGNORECASE)
_LPG_SUBSIDY = re.compile(r"LPG\s+SUBSIDY", re.IGNORECASE)
_GPAY_PAID = re.compile(r"^Paid to\s+(.+)$", re.IGNORECASE)
_GPAY_RECEIVED = re.compile(r"^Received from\s+(.+)$", re.IGNORECASE)
_GPAY_TOPUP = re.compile(r"^Top-up to\s+(.+)$", re.IGNORECASE)
_VPA_SUFFIX = re.compile(r"@[a-z0-9.]+$", re.IGNORECASE)
_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def normalize_merchant_description(description: str, source: str = "bank") -> str:
    if not description or not description.strip():
        return description

    text = description.strip()
    for step in _normalization_pipeline(source):
        updated = step(text)
        if updated:
            text = updated

    text = _clean_text(text)
    text = apply_aliases(text)
    return text or description.strip()


def apply_aliases(text: str) -> str:
    aliases = _load_aliases()
    if not aliases:
        return text

    lookup_key = _alias_key(text)
    if lookup_key in aliases:
        return aliases[lookup_key]

    # Partial match on tokens for compressed PDF names (e.g. ZerodhaBrokingLtd)
    compact_key = lookup_key.replace(" ", "")
    for alias_key, display in aliases.items():
        compact_alias = alias_key.replace(" ", "")
        if compact_alias and compact_alias in compact_key:
            return display

    return text


def _normalization_pipeline(source: str) -> list[Callable[[str], Optional[str]]]:
    steps: list[Callable[[str], Optional[str]]] = [
        _from_cc_upi_prefix,
        _from_upi,
        _from_ach,
        _from_ach_space,
        _from_neft_in,
        _from_neft_dr,
        _from_atw,
        _from_billpay,
        _from_sms_charge,
        _from_interest,
        _from_rd_installment,
        _from_lpg_subsidy,
        _from_interest_paid,
    ]
    if source == "gpay":
        steps = [_from_gpay, _from_upi] + steps[1:]
    return steps


def _from_cc_upi_prefix(text: str) -> Optional[str]:
    if text.upper().startswith("UPI-"):
        return text[4:].strip()
    return None


def _from_upi(text: str) -> Optional[str]:
    match = _UPI_PREFIX.match(text)
    if not match:
        return None
    remainder = match.group(1).rstrip("/")
    parts = [part.strip() for part in remainder.split("/") if part.strip()]
    if not parts:
        return remainder
    return _pick_merchant_part(parts)


def _pick_merchant_part(parts: list[str]) -> str:
    filtered: list[str] = []
    for part in parts:
        token = part.strip()
        upper = token.upper()
        if upper in _BANK_CODES:
            continue
        if len(token) <= 4 and token.isupper():
            continue
        if _VPA_SUFFIX.search(token):
            token = _VPA_SUFFIX.sub("", token)
        filtered.append(token)

    if not filtered:
        return parts[0]

    def score(value: str) -> tuple[int, int]:
        points = len(value)
        if " " in value:
            points += 30
        if value[:1].isupper():
            points += 10
        if value.islower() and len(value) > 12:
            points -= 15
        return (points, len(value))

    return max(filtered, key=score)


def _from_ach(text: str) -> Optional[str]:
    match = _ACH.match(text)
    return match.group(1).strip() if match else None


def _from_ach_space(text: str) -> Optional[str]:
    match = _ACH_SPACE.match(text)
    return match.group(1).strip() if match else None


def _from_interest_paid(text: str) -> Optional[str]:
    return "Interest Paid" if _INTEREST_PAID.match(text) else None


def _from_neft_in(text: str) -> Optional[str]:
    match = _NEFT_IN.match(text)
    return match.group(1).strip() if match else None


def _from_neft_dr(text: str) -> Optional[str]:
    match = _NEFT_DR.match(text)
    return match.group(1).strip() if match else None


def _from_atw(text: str) -> Optional[str]:
    match = _ATW.match(text)
    return f"ATM Withdrawal ({match.group(1).strip()})" if match else None


def _from_billpay(text: str) -> Optional[str]:
    if _BILLPAY.match(text):
        return "Credit Card Bill Payment"
    return None


def _from_sms_charge(text: str) -> Optional[str]:
    return "SMS Charges" if _SMS_CHARGE.match(text) else None


def _from_interest(text: str) -> Optional[str]:
    return "Interest Paid" if _INTEREST.search(text) else None


def _from_rd_installment(text: str) -> Optional[str]:
    return "RD Installment" if _RD_INSTALLMENT.search(text) else None


def _from_lpg_subsidy(text: str) -> Optional[str]:
    return "LPG Subsidy" if _LPG_SUBSIDY.search(text) else None


def _from_gpay(text: str) -> Optional[str]:
    for pattern in (_GPAY_PAID, _GPAY_RECEIVED, _GPAY_TOPUP):
        match = pattern.match(text)
        if match:
            return match.group(1).strip()
    return None


def _clean_text(text: str) -> str:
    text = text.replace("_", " ")
    text = _VPA_SUFFIX.sub("", text)
    text = re.sub(r"\s+", " ", text).strip()
    if text.isupper() and len(text) > 4:
        return text.title()
    return text


def _alias_key(text: str) -> str:
    return _NON_ALNUM.sub(" ", text.lower()).strip()


@lru_cache(maxsize=1)
def _load_aliases() -> dict[str, str]:
    if not _CONFIG_PATH.exists():
        return {}
    with _CONFIG_PATH.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    raw_aliases = data.get("aliases", {})
    return {_alias_key(key): value for key, value in raw_aliases.items()}


def reload_aliases() -> None:
    _load_aliases.cache_clear()

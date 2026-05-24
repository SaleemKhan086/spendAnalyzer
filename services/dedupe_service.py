from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Optional

from db.schema import TransactionRecord

_TRANSFER_CATEGORY = "Transfer"
_DEDUPE_TAG_PREFIX = "duplicate_of:"
_EXCLUDE_TAG = "exclude:spend"


@dataclass
class DuplicateGroup:
    primary_id: str
    member_ids: list[str] = field(default_factory=list)
    reason: str = ""


@dataclass
class DedupeResult:
    groups: list[DuplicateGroup] = field(default_factory=list)
    tagged: int = 0


def find_cross_source_duplicates(records: list[TransactionRecord]) -> list[DuplicateGroup]:
    by_date_amount: dict[tuple[date, str], list[TransactionRecord]] = {}
    for record in records:
        if record.tags and _EXCLUDE_TAG in record.tags:
            continue
        key = (record.date, _amount_key(record.amount))
        by_date_amount.setdefault(key, []).append(record)

    groups: list[DuplicateGroup] = []
    seen_ids: set[str] = set()

    for bucket in by_date_amount.values():
        if len(bucket) < 2:
            continue
        sources = {record.source for record in bucket}
        if len(sources) < 2:
            continue

        linked = _link_bucket(bucket)
        for group in linked:
            if group.primary_id in seen_ids:
                continue
            seen_ids.update(group.member_ids)
            groups.append(group)

    return groups


def apply_dedupe_tags(
    records: list[TransactionRecord],
    groups: list[DuplicateGroup],
) -> DedupeResult:
    by_id = {record.id: record for record in records}
    tagged = 0

    for group in groups:
        primary = by_id.get(group.primary_id)
        if primary is None:
            continue
        for member_id in group.member_ids:
            if member_id == group.primary_id:
                continue
            member = by_id.get(member_id)
            if member is None:
                continue
            member.tags = _set_tag(member.tags, f"{_DEDUPE_TAG_PREFIX}{group.primary_id}")
            member.tags = _set_tag(member.tags, _EXCLUDE_TAG)
            if not member.category:
                member.category = _TRANSFER_CATEGORY
                member.category_source = "dedupe"
            tagged += 1

        if not primary.category and group.reason.startswith("transfer"):
            primary.category = _TRANSFER_CATEGORY
            primary.category_source = "dedupe"

    return DedupeResult(groups=groups, tagged=tagged)


def tag_internal_transfers(records: list[TransactionRecord]) -> int:
    updated = 0
    transfer_markers = (
        "credit card bill payment",
        "atm withdrawal",
    )
    for record in records:
        description = (record.description or "").lower()
        if not any(marker in description for marker in transfer_markers):
            continue
        if record.category == _TRANSFER_CATEGORY and record.category_source:
            continue
        record.category = _TRANSFER_CATEGORY
        record.category_source = record.category_source or "dedupe"
        record.tags = _set_tag(record.tags, _EXCLUDE_TAG)
        updated += 1
    return updated


def _link_bucket(bucket: list[TransactionRecord]) -> list[DuplicateGroup]:
    groups: list[DuplicateGroup] = []
    used: set[str] = set()

    for left in bucket:
        if left.id in used:
            continue
        cluster = [left]
        for right in bucket:
            if right.id == left.id or right.id in used:
                continue
            if _records_match(left, right):
                cluster.append(right)

        if len(cluster) < 2:
            continue

        primary = _pick_primary(cluster)
        members = [record.id for record in cluster]
        for record in cluster:
            used.add(record.id)

        reason = _match_reason(left, cluster[1]) if len(cluster) > 1 else "cross_source"
        groups.append(
            DuplicateGroup(
                primary_id=primary.id,
                member_ids=members,
                reason=reason,
            )
        )

    return groups


def _records_match(left: TransactionRecord, right: TransactionRecord) -> bool:
    if left.source == right.source:
        return False
    if _normalize_desc(left.description) == _normalize_desc(right.description):
        return True
    if _upi_ids_match(left, right):
        return True
    return _fuzzy_description_match(left.description, right.description)


def _upi_ids_match(left: TransactionRecord, right: TransactionRecord) -> bool:
    ids: list[str] = []
    for record in (left, right):
        if record.cheque_number and record.cheque_number.isdigit():
            ids.append(record.cheque_number)
        if record.raw:
            for match in re.findall(r"\b\d{10,14}\b", record.raw):
                ids.append(match)
    if len(ids) < 2:
        return False
    return len(set(ids)) < len(ids)


def _fuzzy_description_match(left: Optional[str], right: Optional[str]) -> bool:
    a = _normalize_desc(left)
    b = _normalize_desc(right)
    if not a or not b:
        return False
    if a == b:
        return True
    shorter, longer = (a, b) if len(a) <= len(b) else (b, a)
    if len(shorter) >= 4 and shorter in longer:
        return True
    return False


def _pick_primary(cluster: list[TransactionRecord]) -> TransactionRecord:
    source_rank = {"bank": 0, "credit_card": 1, "gpay": 2}

    def sort_key(record: TransactionRecord) -> tuple[int, int]:
        return (source_rank.get(record.source, 9), 0 if record.raw else 1)

    return sorted(cluster, key=sort_key)[0]


def _match_reason(left: TransactionRecord, right: TransactionRecord) -> str:
    if _upi_ids_match(left, right):
        return "upi_id_match"
    if _normalize_desc(left.description) == _normalize_desc(right.description):
        return "description_match"
    return "transfer:fuzzy_description"


def _normalize_desc(text: Optional[str]) -> str:
    if not text:
        return ""
    cleaned = re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
    return cleaned


def _amount_key(amount: Decimal) -> str:
    return f"{abs(amount):.2f}"


def _set_tag(existing: Optional[str], tag: str) -> str:
    tags = [part.strip() for part in (existing or "").split(",") if part.strip()]
    if tag not in tags:
        tags.append(tag)
    return ",".join(tags)


def make_dedupe_group_id(primary_id: str, member_ids: list[str]) -> str:
    digest = hashlib.sha256(",".join(sorted([primary_id, *member_ids])).encode()).hexdigest()
    return digest[:12]

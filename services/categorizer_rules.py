from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

import yaml

from db.schema import TransactionRecord

_CONFIG_DIR = Path(__file__).resolve().parents[1] / "config"
_RULES_PATH = _CONFIG_DIR / "rules.yaml"
_CATEGORIES_PATH = _CONFIG_DIR / "categories.yaml"


@dataclass(frozen=True)
class CategoryRule:
    name: str
    category: str
    priority: int
    match: dict[str, Any]


@dataclass(frozen=True)
class CategoryInfo:
    name: str
    keywords: list[str]
    budget: Optional[int]


def load_category_names() -> list[str]:
    data = _load_categories_yaml()
    names = [item["name"] for item in data.get("categories", []) if item.get("name")]
    return names or ["Uncategorized"]


def load_default_category() -> str:
    data = _load_categories_yaml()
    return data.get("default", "Uncategorized")


def load_rules() -> list[CategoryRule]:
    if not _RULES_PATH.exists():
        return []
    with _RULES_PATH.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    rules: list[CategoryRule] = []
    for raw in data.get("rules", []):
        rules.append(
            CategoryRule(
                name=raw["name"],
                category=raw["category"],
                priority=int(raw.get("priority", 0)),
                match=raw.get("match", {}),
            )
        )
    return sorted(rules, key=lambda rule: rule.priority, reverse=True)


def categorize_by_rules(record: TransactionRecord) -> Optional[str]:
    description = (record.description or "").lower()
    for rule in load_rules():
        if _rule_matches(rule, record, description):
            return rule.category
    return None


def _rule_matches(rule: CategoryRule, record: TransactionRecord, description: str) -> bool:
    match = rule.match

    tx_type = match.get("type")
    if tx_type and record.type != tx_type:
        return False

    sources = match.get("source_in")
    if sources and record.source not in sources:
        return False

    amount_sign = match.get("amount_sign")
    if amount_sign == "negative" and record.amount >= 0:
        return False
    if amount_sign == "positive" and record.amount <= 0:
        return False

    contains = match.get("description_contains") or []
    if contains and not any(token.lower() in description for token in contains):
        return False

    patterns = match.get("description_regex") or []
    for pattern in patterns:
        if re.search(pattern, record.description or "", re.IGNORECASE):
            return True
    if patterns and not contains:
        return False
    if patterns and contains:
        # regex-only rules without contains still need regex hit
        if not any(re.search(p, record.description or "", re.IGNORECASE) for p in patterns):
            return False

    if contains or patterns:
        return True
    return bool(tx_type or sources or amount_sign)


@lru_cache(maxsize=1)
def _load_categories_yaml() -> dict[str, Any]:
    if not _CATEGORIES_PATH.exists():
        return {}
    with _CATEGORIES_PATH.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def reload_rules_config() -> None:
    _load_categories_yaml.cache_clear()

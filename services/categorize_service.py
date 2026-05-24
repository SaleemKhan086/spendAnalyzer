from __future__ import annotations

import os
from dataclasses import dataclass

from db.repository import TransactionRepository
from services.categorizer_llm import categorize_batch_with_llm
from services.categorizer_rules import categorize_by_rules, load_default_category


@dataclass
class CategorizeRunResult:
    rule_applied: int = 0
    llm_applied: int = 0
    llm_failed: int = 0
    llm_low_confidence: int = 0
    unchanged: int = 0


def run_categorization(
    repo: TransactionRepository,
    *,
    recategorize: bool = False,
    use_llm: bool = False,
    llm_model: str | None = None,
    llm_batch_size: int | None = None,
) -> CategorizeRunResult:
    use_llm = use_llm or os.environ.get("USE_LLM_CATEGORIZATION", "").lower() in {
        "1",
        "true",
        "yes",
    }
    records = repo.fetch_for_categorization(recategorize=recategorize)
    result = CategorizeRunResult()
    default_category = load_default_category()

    uncategorized_for_llm = []
    for record in records:
        category = categorize_by_rules(record)
        if category:
            if recategorize or record.category != category or record.category_source != "rule":
                repo.set_category(record.id, category, "rule")
                result.rule_applied += 1
            else:
                result.unchanged += 1
            continue

        if record.category and not recategorize:
            result.unchanged += 1
            continue

        uncategorized_for_llm.append(record)

    if use_llm and uncategorized_for_llm:
        llm_results, stats = categorize_batch_with_llm(
            uncategorized_for_llm,
            model=llm_model or os.environ.get("OLLAMA_MODEL", "devstral-2"),
            batch_size=llm_batch_size,
        )
        for item in llm_results:
            repo.set_category(
                item.transaction_id,
                item.category,
                "llm",
                audit_note=item.raw_response[:500],
            )
        result.llm_applied = stats.categorized
        result.llm_failed = stats.failed
        result.llm_low_confidence = stats.skipped_low_confidence

        categorized_ids = {item.transaction_id for item in llm_results}
        for record in uncategorized_for_llm:
            if record.id in categorized_ids:
                continue
            if recategorize or not record.category:
                repo.set_category(record.id, default_category, "llm")
                result.llm_failed += 1
    else:
        result.unchanged += len(uncategorized_for_llm)

    repo.commit()
    return result

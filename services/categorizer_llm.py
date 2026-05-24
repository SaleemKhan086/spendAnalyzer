from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Callable, Optional

from db.schema import TransactionRecord
from services.categorizer_rules import load_category_names, load_default_category

DEFAULT_MODEL = os.environ.get("OLLAMA_MODEL", "devstral-2")
DEFAULT_OLLAMA_URL = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
_DEFAULT_BATCH_SIZE = 10
_MIN_CONFIDENCE = float(os.environ.get("LLM_MIN_CONFIDENCE", "0.5"))
_MAX_RETRIES = int(os.environ.get("LLM_CATEGORIZE_RETRIES", "2"))
_OLLAMA_TIMEOUT = int(os.environ.get("LLM_OLLAMA_TIMEOUT", "0"))  # 0 = auto from batch size


@dataclass(frozen=True)
class LlmCategoryResult:
    transaction_id: str
    category: str
    confidence: float
    raw_response: str


@dataclass
class LlmCategorizeStats:
    categorized: int = 0
    failed: int = 0
    skipped_low_confidence: int = 0


def get_llm_batch_size(override: int | None = None) -> int:
    """Read batch size from override, then LLM_CATEGORIZE_BATCH_SIZE env, then default."""
    if override is not None:
        return max(1, override)
    raw = os.environ.get("LLM_CATEGORIZE_BATCH_SIZE", "").strip()
    if raw:
        return max(1, int(raw))
    return _DEFAULT_BATCH_SIZE


def categorize_batch_with_llm(
    records: list[TransactionRecord],
    *,
    model: str = DEFAULT_MODEL,
    base_url: str = DEFAULT_OLLAMA_URL,
    batch_size: int | None = None,
    chat_fn: Optional[Callable[[str, str], str]] = None,
) -> tuple[list[LlmCategoryResult], LlmCategorizeStats]:
    if not records:
        return [], LlmCategorizeStats()

    batch_size = get_llm_batch_size(batch_size)
    categories = load_category_names()
    default_category = load_default_category()
    allowed = {name.lower(): name for name in categories}
    stats = LlmCategorizeStats()
    results: list[LlmCategoryResult] = []

    total_batches = (len(records) + batch_size - 1) // batch_size
    print(
        f"LLM categorization: {len(records)} transaction(s), "
        f"batch size {batch_size}, {total_batches} batch(es) to process, model={model}",
        flush=True,
    )

    for batch_index, start in enumerate(range(0, len(records), batch_size), start=1):
        batch = records[start : start + batch_size]
        prompt = _build_prompt(batch, categories)
        batch_categorized = 0
        batch_unmatched = 0
        batch_low_confidence = 0
        try:
            raw = _chat_with_retries(
                prompt,
                model,
                base_url=base_url,
                batch_len=len(batch),
                chat_fn=chat_fn,
            )
        except Exception as exc:
            stats.failed += len(batch)
            print(
                f"  Batch {batch_index}/{total_batches} failed "
                f"({len(batch)} transaction(s)): {exc}",
                flush=True,
            )
            continue

        parsed = _parse_llm_response(raw, allowed, default_category)
        if not parsed:
            print(
                f"  Batch {batch_index}/{total_batches}: model response was not valid JSON",
                flush=True,
            )
        by_id = {item.transaction_id: item for item in parsed}
        for record in batch:
            item = by_id.get(record.id)
            if item is None:
                stats.failed += 1
                batch_unmatched += 1
                continue
            if item.confidence < _MIN_CONFIDENCE:
                stats.skipped_low_confidence += 1
                batch_low_confidence += 1
                continue
            results.append(item)
            stats.categorized += 1
            batch_categorized += 1

        detail = f"{batch_categorized} categorized"
        if batch_unmatched:
            detail += f", {batch_unmatched} unmatched"
        if batch_low_confidence:
            detail += f", {batch_low_confidence} low confidence"
        print(
            f"  Batch {batch_index}/{total_batches} processed "
            f"({len(batch)} transaction(s), {detail})",
            flush=True,
        )

    return results, stats


def _build_prompt(records: list[TransactionRecord], categories: list[str]) -> str:
    lines = [
        "You categorize bank transactions. Reply with JSON only.",
        "Schema: {\"items\": [{\"id\": \"<transaction_id>\", \"category\": \"<one of the list>\", \"confidence\": 0.0-1.0}]}",
        f"Allowed categories: {', '.join(categories)}",
        "Pick the single best category per transaction. Use confidence below 0.5 if unsure.",
        "",
        "Transactions:",
    ]
    for index, record in enumerate(records, start=1):
        amount = float(record.amount)
        lines.append(
            f"{index}. id={record.id} date={record.date.isoformat()} "
            f"amount={amount:.2f} type={record.type} source={record.source} "
            f"description={record.description!r}"
        )
    return "\n".join(lines)


def _parse_llm_response(
    raw: str,
    allowed: dict[str, str],
    default_category: str,
) -> list[LlmCategoryResult]:
    payload = _extract_json(raw)
    if payload is None:
        return []

    items = payload.get("items", payload if isinstance(payload, list) else [])
    results: list[LlmCategoryResult] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        tx_id = str(item.get("id", "")).strip()
        if not tx_id:
            continue
        category_raw = str(item.get("category", default_category)).strip()
        category = allowed.get(category_raw.lower(), default_category)
        try:
            confidence = float(item.get("confidence", 0.7))
        except (TypeError, ValueError):
            confidence = 0.7
        results.append(
            LlmCategoryResult(
                transaction_id=tx_id,
                category=category,
                confidence=confidence,
                raw_response=raw,
            )
        )
    return results


def _extract_json(text: str) -> Optional[dict | list]:
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    match = re.search(r"\{[\s\S]*\}|\[[\s\S]*\]", text)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


def _timeout_for_batch(batch_len: int) -> int:
    if _OLLAMA_TIMEOUT > 0:
        return _OLLAMA_TIMEOUT
    # ~15s per transaction headroom; cap at 10 minutes for slow local models
    return min(600, 90 + batch_len * 15)


def _chat_with_retries(
    prompt: str,
    model: str,
    *,
    base_url: str,
    batch_len: int,
    chat_fn: Optional[Callable[[str, str], str]],
) -> str:
    timeout = _timeout_for_batch(batch_len)
    last_error: Exception | None = None

    for attempt in range(_MAX_RETRIES + 1):
        try:
            if chat_fn is not None:
                return chat_fn(prompt, model)
            return _ollama_chat(prompt, model=model, base_url=base_url, timeout=timeout)
        except Exception as exc:
            last_error = exc
            if attempt >= _MAX_RETRIES:
                break
            wait_s = 3 * (attempt + 1)
            print(
                f"  Batch retry {attempt + 1}/{_MAX_RETRIES} after error "
                f"(waiting {wait_s}s, timeout={timeout}s): {exc}",
                flush=True,
            )
            time.sleep(wait_s)

    assert last_error is not None
    raise last_error


def _ollama_chat(prompt: str, *, model: str, base_url: str, timeout: int = 120) -> str:
    url = f"{base_url.rstrip('/')}/api/chat"
    body = json.dumps(
        {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "format": "json",
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Ollama request failed: {exc}") from exc

    message = data.get("message") or {}
    content = message.get("content", "")
    if not content:
        raise RuntimeError("Ollama returned empty response")
    return content

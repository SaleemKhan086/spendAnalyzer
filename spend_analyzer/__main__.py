from __future__ import annotations

import argparse
import sys
from pathlib import Path

from db.repository import TransactionRepository
from services.categorize_service import run_categorization
from services.dedupe_service import apply_dedupe_tags, find_cross_source_duplicates, tag_internal_transfers
from services.import_service import import_statement_file, import_statements_folder


def _print_folder_result(result) -> None:
    print(f"Imported {len(result.imported)} file(s), {result.total_inserted} new transaction(s)")
    for item in result.imported:
        print(f"  ✓ {item.file_name}: inserted {item.inserted}, skipped {item.skipped}")

    for skipped_path, chosen_path, reason in result.skipped_duplicate:
        print(f"  ⊘ {skipped_path.name} — {reason} (kept {chosen_path.name})")

    for skipped_path, reason in result.skipped_no_parser:
        print(f"  ⊘ {skipped_path.name} — {reason}")

    for path, message in result.errors:
        print(f"  ✗ {path.name}: {message}", file=sys.stderr)


def _cmd_import(args: argparse.Namespace) -> int:
    path = Path(args.path)
    if not path.exists():
        print(f"Path not found: {path}", file=sys.stderr)
        return 1

    if path.is_dir():
        result = import_statements_folder(path, update_existing=args.update)
        _print_folder_result(result)
        return 1 if result.errors else 0

    result = import_statement_file(path, update_existing=args.update)
    print(f"Imported {path.name}")
    print(f"  Inserted: {result.inserted}")
    print(f"  Skipped (duplicates): {result.skipped}")
    if result.errors:
        print(f"  Errors: {len(result.errors)}")
        for err in result.errors[:5]:
            print(f"    - {err}")
    return 0


def _cmd_normalize(_: argparse.Namespace) -> int:
    repo = TransactionRepository.from_path()
    try:
        updated = repo.normalize_all_descriptions()
        print(f"Normalized {updated} transaction description(s)")
        return 0
    finally:
        repo.session.close()


def _cmd_categorize(args: argparse.Namespace) -> int:
    repo = TransactionRepository.from_path()
    try:
        result = run_categorization(
            repo,
            recategorize=args.recategorize,
            use_llm=args.use_llm,
            llm_model=args.model,
            llm_batch_size=args.batch_size,
        )
        print(
            f"Categorized: {result.rule_applied} by rules, "
            f"{result.llm_applied} by LLM"
        )
        if args.use_llm:
            print(
                f"  LLM failed/skipped: {result.llm_failed}, "
                f"low confidence: {result.llm_low_confidence}"
            )
        if result.unchanged:
            print(f"  Unchanged / still uncategorized: {result.unchanged}")
        return 0
    finally:
        repo.session.close()


def _cmd_dedupe(_: argparse.Namespace) -> int:
    repo = TransactionRepository.from_path()
    try:
        records = repo.fetch_all_transactions()
        transfer_tagged = tag_internal_transfers(records)
        groups = find_cross_source_duplicates(records)
        dedupe_result = apply_dedupe_tags(records, groups)
        repo.commit()
        print(f"Tagged {transfer_tagged} internal transfer(s)")
        print(f"Linked {len(dedupe_result.groups)} duplicate group(s), {dedupe_result.tagged} transaction(s) tagged")
        return 0
    finally:
        repo.session.close()


def _cmd_list_accounts(_: argparse.Namespace) -> int:
    repo = TransactionRepository.from_path()
    try:
        accounts = repo.list_accounts()
        if not accounts:
            print("No accounts in database yet.")
            return 0
        for account in accounts:
            name = account.account_name or "—"
            print(f"{account.account_number}  {account.bank}  {name}")
        return 0
    finally:
        repo.session.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="spend_analyzer")
    subparsers = parser.add_subparsers(dest="command", required=True)

    import_parser = subparsers.add_parser(
        "import",
        help="Import statement file(s); pass a folder to scan statements/",
    )
    import_parser.add_argument(
        "path",
        help="Statement file or folder (e.g. statements/)",
    )
    import_parser.add_argument(
        "--update",
        action="store_true",
        help="Update existing transactions on id match (default: skip duplicates)",
    )
    import_parser.set_defaults(func=_cmd_import)

    list_parser = subparsers.add_parser("list-accounts", help="List imported accounts")
    list_parser.set_defaults(func=_cmd_list_accounts)

    normalize_parser = subparsers.add_parser(
        "normalize",
        help="Normalize merchant names on all stored transactions",
    )
    normalize_parser.set_defaults(func=_cmd_normalize)

    categorize_parser = subparsers.add_parser(
        "categorize",
        help="Apply rule-based (and optional LLM) categorization",
    )
    categorize_parser.add_argument(
        "--recategorize",
        action="store_true",
        help="Re-run categorization on all transactions",
    )
    categorize_parser.add_argument(
        "--use-llm",
        action="store_true",
        help="Use local Ollama for uncategorized rows (or set USE_LLM_CATEGORIZATION=true)",
    )
    categorize_parser.add_argument(
        "--model",
        default=None,
        help="Ollama model name (default: OLLAMA_MODEL or devstral-2)",
    )
    categorize_parser.add_argument(
        "--batch-size",
        type=int,
        default=None,
        help="LLM batch size (default: LLM_CATEGORIZE_BATCH_SIZE env or 10)",
    )
    categorize_parser.set_defaults(func=_cmd_categorize)

    dedupe_parser = subparsers.add_parser(
        "dedupe",
        help="Tag cross-source duplicates and internal transfers",
    )
    dedupe_parser.set_defaults(func=_cmd_dedupe)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

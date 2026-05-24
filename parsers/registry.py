from __future__ import annotations

from pathlib import Path

from models.transaction import ParsedStatement
from parsers.base import StatementParser
from parsers.gpay_pdf import GpayPdfParser
from parsers.hdfc_credit_card_pdf import HdfcCreditCardPdfParser
from parsers.hdfc_excel import HdfcExcelParser
from parsers.pnb_csv import PnbCsvParser

_DEFAULT_PARSERS: list[StatementParser] = [
    GpayPdfParser(),
    HdfcCreditCardPdfParser(),
    PnbCsvParser(),
    HdfcExcelParser(),
]


def get_parsers() -> list[StatementParser]:
    return list(_DEFAULT_PARSERS)


def detect_parser(path: Path, parsers: list[StatementParser] | None = None) -> StatementParser | None:
    for parser in parsers or get_parsers():
        if parser.can_parse(path):
            return parser
    return None


def parse_statement(path: Path, parsers: list[StatementParser] | None = None) -> tuple[StatementParser, ParsedStatement]:
    parser = detect_parser(path)
    if parser is None:
        raise ValueError(f"No parser found for: {path}")
    return parser, parser.parse(path)


def parse_all_statements(
    path: Path,
    parsers: list[StatementParser] | None = None,
) -> list[ParsedStatement]:
    parser = detect_parser(path, parsers)
    if parser is None:
        raise ValueError(f"No parser found for: {path}")

    parse_all = getattr(parser, "parse_all", None)
    if callable(parse_all):
        return parse_all(path)
    return [parser.parse(path)]

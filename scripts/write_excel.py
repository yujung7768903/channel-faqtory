#!/usr/bin/env python3
"""Write channel-talk FAQ bulk-upload excel file(s) from structured FAQ entries JSON.

Run: python3 scripts/write_excel.py <entries_json_path> [--template PATH] [--output-prefix PREFIX]
"""
import argparse
import json
import sys
from pathlib import Path

import openpyxl

QUESTION_COLS = 11
MAX_QUESTION_LEN = 100
MAX_ANSWER_LEN = 500
MAX_ROWS_PER_FILE = 1000
SHEET_NAME = "FAQs(Fix Me)"
FORMULA_TRIGGER_CHARS = ("=", "+", "-", "@")
HEADER = (
    ["id", "language"]
    + [f"question{i}" for i in range(1, QUESTION_COLS + 1)]
    + ["answer", "publishState"]
)
DEFAULT_TEMPLATE = str(
    Path(__file__).resolve().parent.parent / "assets" / "faq_upload_template_ko.xlsx"
)


def truncate(text: str, max_len: int) -> str:
    """Hard-cut safety net for text that still exceeds max_len after agent summarization."""
    if text is None:
        return ""
    text = str(text)
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def sanitize_formula(text: str) -> str:
    """Neutralize leading formula-trigger characters (CWE-1236) so openpyxl/Excel
    write the value as literal text instead of a live formula. Crawled FAQ content
    is untrusted and may start with =, +, -, or @.
    """
    if text is None:
        return text
    text = str(text)
    if text.startswith(FORMULA_TRIGGER_CHARS):
        return "'" + text
    return text


def entry_to_row(entry: dict) -> list:
    # Sanitize before truncating: truncate() enforces the final length cap, so
    # doing it last guarantees the added "'" guard can never push a cell over
    # MAX_QUESTION_LEN/MAX_ANSWER_LEN (sanitize-then-truncate keeps the prefix
    # inside the bound; truncate-then-sanitize could push an already-max-length
    # cell one character over).
    questions = [
        truncate(sanitize_formula(q), MAX_QUESTION_LEN) for q in entry.get("questions", [])
    ]
    questions = questions[:QUESTION_COLS]
    questions += [None] * (QUESTION_COLS - len(questions))
    return (
        [None]  # id: 항상 빈 값 (신규 등록 전용)
        + [entry.get("language", "ko")]
        + questions
        + [truncate(sanitize_formula(entry.get("answer", "")), MAX_ANSWER_LEN)]
        + [entry.get("publishState", "unpublished")]
    )


def chunk_entries(entries: list, size: int = MAX_ROWS_PER_FILE) -> list:
    return [entries[i : i + size] for i in range(0, len(entries), size)]


def write_faq_files(entries: list, template_path: str, output_prefix: str) -> list:
    chunks = chunk_entries(entries)
    output_paths = []
    for idx, chunk in enumerate(chunks, start=1):
        wb = openpyxl.load_workbook(template_path)
        ws = wb[SHEET_NAME]
        for row_idx, entry in enumerate(chunk, start=2):
            for col_idx, value in enumerate(entry_to_row(entry), start=1):
                ws.cell(row=row_idx, column=col_idx, value=value)
        suffix = f"_{idx}" if len(chunks) > 1 else ""
        out_path = f"{output_prefix}{suffix}.xlsx"
        wb.save(out_path)
        output_paths.append(out_path)
    return output_paths


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Write channel-talk FAQ bulk-upload excel file(s) from structured FAQ entries JSON."
    )
    parser.add_argument("entries_json", help="Path to JSON array of FAQ entry dicts")
    parser.add_argument("--template", default=DEFAULT_TEMPLATE)
    parser.add_argument("--output-prefix", default="faq_upload")
    args = parser.parse_args()

    with open(args.entries_json, encoding="utf-8") as f:
        entries = json.load(f)

    if not entries:
        print("No FAQ entries to write; skipping excel generation.", file=sys.stderr)
        return 1

    paths = write_faq_files(entries, args.template, args.output_prefix)
    print(json.dumps({"files": paths, "count": len(entries)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

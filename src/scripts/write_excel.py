#!/usr/bin/env python3
"""구조화된 FAQ 항목 JSON으로부터 채널톡 FAQ 일괄 등록용 엑셀 파일을 생성한다.

실행: python3 src/scripts/write_excel.py <entries_json_path> [--template PATH] [--output-prefix PREFIX]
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
SUMMARY_SHEET_NAME = "요약"
SUMMARY_HEADER = ["번호", "파일명", "상태"]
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
    """에이전트 요약 후에도 max_len을 넘는 텍스트를 강제로 잘라내는 안전망."""
    if text is None:
        return ""
    text = str(text)
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def sanitize_formula(text: str) -> str:
    """수식 트리거 문자(CWE-1236)로 시작하는 텍스트를 무력화해서, openpyxl/Excel이
    이를 실제 수식이 아니라 문자 그대로 쓰도록 만든다. 크롤링된 FAQ 내용은
    신뢰할 수 없으며 =, +, -, @로 시작할 수 있다.
    """
    if text is None:
        return text
    text = str(text)
    if text.startswith(FORMULA_TRIGGER_CHARS):
        return "'" + text
    return text


def entry_to_row(entry: dict) -> list:
    """FAQ 항목 dict를 엑셀 한 행(question1~11, answer 등)의 값 목록으로 변환한다."""
    # 잘라내기 전에 먼저 정제(sanitize)한다: truncate()가 최종 길이 제한을
    # 강제하므로, 정제를 먼저 해야 추가된 "'" 보호문자가 셀 길이를
    # MAX_QUESTION_LEN/MAX_ANSWER_LEN 이상으로 밀어내는 일이 없다
    # (정제 후 자르기는 접두사를 항상 범위 안에 유지시키지만, 자르기 후 정제는
    # 이미 최대 길이인 셀을 한 글자 초과시킬 수 있다).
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
    """FAQ 항목 목록을 파일당 최대 size개씩(엑셀 한 시트 행 수 제한) 나눈다."""
    return [entries[i : i + size] for i in range(0, len(entries), size)]


def add_summary_sheet(wb, file_statuses: list) -> None:
    """파일별 처리 상태(번호/파일명/상태)를 나열하는 '요약' 시트를 추가한다."""
    ws = wb.create_sheet(SUMMARY_SHEET_NAME)
    ws.append(SUMMARY_HEADER)
    for idx, item in enumerate(file_statuses, start=1):
        ws.append([idx, sanitize_formula(item.get("file", "")), item.get("status", "")])


def write_faq_files(
    entries: list, template_path: str, output_prefix: str, file_statuses: list = None
) -> list:
    """FAQ 항목들을 템플릿에 채워 넣어 엑셀 파일(들)을 생성하고, 생성된 경로 목록을 반환한다."""
    chunks = chunk_entries(entries)
    output_paths = []
    for idx, chunk in enumerate(chunks, start=1):
        wb = openpyxl.load_workbook(template_path)
        ws = wb[SHEET_NAME]
        for row_idx, entry in enumerate(chunk, start=2):
            for col_idx, value in enumerate(entry_to_row(entry), start=1):
                ws.cell(row=row_idx, column=col_idx, value=value)
        if file_statuses:
            add_summary_sheet(wb, file_statuses)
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
    parser.add_argument(
        "--transcript-json",
        default=None,
        help="Path to transcribe.py's output JSON; adds a '요약' sheet from its file_statuses",
    )
    args = parser.parse_args()

    with open(args.entries_json, encoding="utf-8") as f:
        entries = json.load(f)

    if not entries:
        print("No FAQ entries to write; skipping excel generation.", file=sys.stderr)
        return 1

    file_statuses = None
    if args.transcript_json:
        with open(args.transcript_json, encoding="utf-8") as f:
            file_statuses = json.load(f).get("file_statuses")

    paths = write_faq_files(entries, args.template, args.output_prefix, file_statuses)
    print(json.dumps({"files": paths, "count": len(entries)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

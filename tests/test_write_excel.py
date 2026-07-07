"""Assert-based self-check for scripts/write_excel.py.
Run: python3 tests/test_write_excel.py
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import write_excel as we
import openpyxl

TEMPLATE = os.path.join(
    os.path.dirname(__file__), "..", "assets", "faq_upload_template_ko.xlsx"
)


def test_truncate_keeps_short_text():
    short = "안녕하세요"
    assert we.truncate(short, 100) == short


def test_truncate_hard_cuts_long_text():
    long_text = "가" * 105
    result = we.truncate(long_text, 100)
    assert len(result) == 100
    assert result.endswith("…")


def test_entry_to_row_shape_and_defaults():
    entry = {"questions": ["대표 질문"], "answer": "답변", "language": "ko"}
    row = we.entry_to_row(entry)
    assert len(row) == 15
    assert row[0] is None  # id는 항상 빈 값
    assert row[1] == "ko"
    assert row[2] == "대표 질문"  # question1
    assert row[3] is None  # question2는 값이 없으면 빈 값
    assert row[13] == "답변"  # answer
    assert row[14] == "unpublished"  # publishState 기본값


def test_entry_to_row_truncates_overlong_fields():
    entry = {"questions": ["질" * 105], "answer": "답" * 505}
    row = we.entry_to_row(entry)
    assert len(row[2]) == 100
    assert len(row[13]) == 500


def test_entry_to_row_sanitizes_formula_injection():
    entry = {
        "questions": ["=1+1인가요?"],
        "answer": '=HYPERLINK("http://evil.example","click")',
        "language": "ko",
    }
    row = we.entry_to_row(entry)
    # Guarded with a leading "'" so openpyxl/Excel treat it as literal text.
    assert row[2].startswith("'=")
    assert row[13].startswith("'=")
    assert len(row[2]) <= we.MAX_QUESTION_LEN
    assert len(row[13]) <= we.MAX_ANSWER_LEN

    # Written to a real workbook, the cell must not be a live formula.
    with tempfile.TemporaryDirectory() as tmp:
        prefix = os.path.join(tmp, "faq_upload")
        paths = we.write_faq_files([entry], TEMPLATE, prefix)
        wb = openpyxl.load_workbook(paths[0])
        ws = wb["FAQs(Fix Me)"]
        assert ws.cell(row=2, column=3).data_type != "f"
        assert ws.cell(row=2, column=14).data_type != "f"


def test_entry_to_row_does_not_prefix_safe_text():
    entry = {"questions": ["배송은 언제 되나요?"], "answer": "3일 내 발송됩니다."}
    row = we.entry_to_row(entry)
    assert row[2] == "배송은 언제 되나요?"
    assert row[13] == "3일 내 발송됩니다."


def test_chunk_entries_splits_at_1000():
    entries = [{"questions": ["q"], "answer": "a"} for _ in range(1001)]
    chunks = we.chunk_entries(entries)
    assert len(chunks) == 2
    assert len(chunks[0]) == 1000
    assert len(chunks[1]) == 1


def test_chunk_entries_empty_returns_no_chunks():
    assert we.chunk_entries([]) == []


def test_write_faq_files_creates_single_file_and_preserves_template():
    entries = [
        {"questions": ["언제 배송되나요?"], "answer": "3일 내 발송됩니다.", "language": "ko"}
    ]
    with tempfile.TemporaryDirectory() as tmp:
        prefix = os.path.join(tmp, "faq_upload")
        paths = we.write_faq_files(entries, TEMPLATE, prefix)
        assert paths == [f"{prefix}.xlsx"]

        wb = openpyxl.load_workbook(paths[0])
        assert wb.sheetnames == ["FAQs(Fix Me)", "Example", "Guide"]
        ws = wb["FAQs(Fix Me)"]
        assert [c.value for c in ws[1]] == we.HEADER
        assert ws.cell(row=2, column=3).value == "언제 배송되나요?"


def test_write_faq_files_splits_into_multiple_files():
    entries = [{"questions": [f"질문{i}"], "answer": "답변"} for i in range(1500)]
    with tempfile.TemporaryDirectory() as tmp:
        prefix = os.path.join(tmp, "faq_upload")
        paths = we.write_faq_files(entries, TEMPLATE, prefix)
        assert paths == [f"{prefix}_1.xlsx", f"{prefix}_2.xlsx"]


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print(f"\n{len(tests)} tests passed.")

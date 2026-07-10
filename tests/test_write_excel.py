"""src/scripts/write_excel.py에 대한 assert 기반 자체 점검 테스트.
실행: python3 tests/test_write_excel.py
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "scripts"))
import write_excel as we
import openpyxl

TEMPLATE = os.path.join(
    os.path.dirname(__file__), "..", "src", "assets", "faq_upload_template_ko.xlsx"
)


def test_truncate_keeps_short_text():
    # 제한 길이보다 짧은 텍스트는 그대로 유지되는지 확인한다.
    short = "안녕하세요"
    assert we.truncate(short, 100) == short


def test_truncate_hard_cuts_long_text():
    # 제한 길이를 넘는 텍스트는 "…"로 끝나도록 잘리는지 확인한다.
    long_text = "가" * 105
    result = we.truncate(long_text, 100)
    assert len(result) == 100
    assert result.endswith("…")


def test_entry_to_row_shape_and_defaults():
    # entry_to_row가 올바른 열 개수와 기본값(id는 빈 값, 빈 질문칸, publishState 기본값)을 만드는지 확인한다.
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
    # 질문/답변 필드가 각각의 최대 길이로 잘리는지 확인한다.
    entry = {"questions": ["질" * 105], "answer": "답" * 505}
    row = we.entry_to_row(entry)
    assert len(row[2]) == 100
    assert len(row[13]) == 500


def test_entry_to_row_sanitizes_formula_injection():
    # "="로 시작하는 수식 주입 시도가 무력화되어 실제 엑셀 수식으로 실행되지 않는지 확인한다.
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
    # 수식 트리거 문자로 시작하지 않는 일반 텍스트는 그대로 유지되는지 확인한다.
    entry = {"questions": ["배송은 언제 되나요?"], "answer": "3일 내 발송됩니다."}
    row = we.entry_to_row(entry)
    assert row[2] == "배송은 언제 되나요?"
    assert row[13] == "3일 내 발송됩니다."


def test_chunk_entries_splits_at_1000():
    # 1000행을 초과하는 항목이 파일당 최대 1000개씩 나뉘는지 확인한다.
    entries = [{"questions": ["q"], "answer": "a"} for _ in range(1001)]
    chunks = we.chunk_entries(entries)
    assert len(chunks) == 2
    assert len(chunks[0]) == 1000
    assert len(chunks[1]) == 1


def test_chunk_entries_empty_returns_no_chunks():
    # 빈 목록은 청크가 하나도 생기지 않는지 확인한다.
    assert we.chunk_entries([]) == []


def test_write_faq_files_creates_single_file_and_preserves_template():
    # 항목이 1000개 이하일 때 파일 1개로 생성되고, 템플릿의 시트 구성과 헤더가 보존되는지 확인한다.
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
    # 1000개를 초과하는 항목은 여러 파일(_1, _2, ...)로 나뉘어 생성되는지 확인한다.
    entries = [{"questions": [f"질문{i}"], "answer": "답변"} for i in range(1500)]
    with tempfile.TemporaryDirectory() as tmp:
        prefix = os.path.join(tmp, "faq_upload")
        paths = we.write_faq_files(entries, TEMPLATE, prefix)
        assert paths == [f"{prefix}_1.xlsx", f"{prefix}_2.xlsx"]


def test_write_faq_files_without_file_statuses_omits_summary_sheet():
    # file_statuses를 넘기지 않으면 '요약' 시트가 생성되지 않는지 확인한다.
    entries = [{"questions": ["질문"], "answer": "답변"}]
    with tempfile.TemporaryDirectory() as tmp:
        prefix = os.path.join(tmp, "faq_upload")
        paths = we.write_faq_files(entries, TEMPLATE, prefix)
        wb = openpyxl.load_workbook(paths[0])
        assert we.SUMMARY_SHEET_NAME not in wb.sheetnames


def test_write_faq_files_adds_summary_sheet_from_file_statuses():
    # file_statuses를 넘기면 번호/파일명/상태 형식의 '요약' 시트가 채워지는지 확인한다.
    entries = [{"questions": ["질문"], "answer": "답변"}]
    file_statuses = [
        {"file": "call1.mp3", "status": "완료"},
        {"file": "call2.mp3", "status": "실패"},
        {"file": "call3.mp3", "status": "취소"},
    ]
    with tempfile.TemporaryDirectory() as tmp:
        prefix = os.path.join(tmp, "faq_upload")
        paths = we.write_faq_files(entries, TEMPLATE, prefix, file_statuses)
        wb = openpyxl.load_workbook(paths[0])
        assert we.SUMMARY_SHEET_NAME in wb.sheetnames
        ws = wb[we.SUMMARY_SHEET_NAME]
        assert [c.value for c in ws[1]] == we.SUMMARY_HEADER
        assert [c.value for c in ws[2]] == [1, "call1.mp3", "완료"]
        assert [c.value for c in ws[3]] == [2, "call2.mp3", "실패"]
        assert [c.value for c in ws[4]] == [3, "call3.mp3", "취소"]


def test_write_faq_files_sanitizes_summary_filename_formula_injection():
    # 요약 시트의 파일명 칸에도 수식 주입 방지가 적용되는지 확인한다.
    entries = [{"questions": ["질문"], "answer": "답변"}]
    file_statuses = [{"file": "=HYPERLINK(\"http://evil.example\")", "status": "완료"}]
    with tempfile.TemporaryDirectory() as tmp:
        prefix = os.path.join(tmp, "faq_upload")
        paths = we.write_faq_files(entries, TEMPLATE, prefix, file_statuses)
        wb = openpyxl.load_workbook(paths[0])
        ws = wb[we.SUMMARY_SHEET_NAME]
        assert ws.cell(row=2, column=2).data_type != "f"


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print(f"\n{len(tests)} tests passed.")

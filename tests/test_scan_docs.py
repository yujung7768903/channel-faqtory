"""src/scripts/scan_docs.py에 대한 assert 기반 자체 점검 테스트.
실행: python3 tests/test_scan_docs.py
"""
import os
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "scripts"))
import scan_docs as sd
import pypdf


def _make_pdf(path: Path, page_count: int) -> None:
    """지정한 페이지 수만큼 빈 페이지를 가진 테스트용 PDF를 생성한다."""
    writer = pypdf.PdfWriter()
    for _ in range(page_count):
        writer.add_blank_page(width=72, height=72)
    with open(path, "wb") as f:
        writer.write(f)


def test_discover_files_filters_by_extension():
    # 이미지/PDF 확장자만(대소문자 무관) 발견하고, 관련 없는 파일(.txt)은 제외되는지 확인한다.
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "page1.jpg").write_bytes(b"fake")
        (root / "page2.PNG").write_bytes(b"fake")
        (root / "notes.txt").write_text("not a scan")
        sub = root / "sub"
        sub.mkdir()
        _make_pdf(sub / "manual.pdf", 1)

        found = sd._discover_files(root)
        names = sorted(p.name for p in found)

        assert names == ["manual.pdf", "page1.jpg", "page2.PNG"]


def test_discover_files_skips_macos_resource_forks():
    # macOS 부산물 파일(.DS_Store, ._*, __MACOSX 하위)이 발견 목록에서 제외되는지 확인한다.
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "page1.jpg").write_bytes(b"fake")
        (root / "._page1.jpg").write_bytes(b"fake")
        (root / ".DS_Store").write_bytes(b"fake")
        macosx = root / "__MACOSX"
        macosx.mkdir()
        (macosx / "page1.jpg").write_bytes(b"fake")

        found = sd._discover_files(root)

        assert [p.name for p in found] == ["page1.jpg"]


def test_chunk_pages_exact_multiple():
    # 페이지 수가 청크 크기의 정확한 배수일 때 균등하게 나뉘는지 확인한다.
    assert sd._chunk_pages(40) == ["1-20", "21-40"]


def test_chunk_pages_remainder():
    # 나머지가 남는 경우 마지막 구간이 남은 페이지만큼만 생기는지 확인한다.
    assert sd._chunk_pages(45) == ["1-20", "21-40", "41-45"]


def test_chunk_pages_under_chunk_size():
    # 페이지 수가 청크 크기보다 작으면 구간 하나로만 나뉘는지 확인한다.
    assert sd._chunk_pages(5) == ["1-5"]


def test_chunk_pages_zero_and_one():
    # 경계값(0페이지, 1페이지)에서도 올바르게 동작하는지 확인한다.
    assert sd._chunk_pages(0) == []
    assert sd._chunk_pages(1) == ["1"]


def test_scan_docs_folder_input():
    # 폴더 입력 시 이미지/PDF가 올바른 매니페스트 항목으로 변환되는지 확인한다.
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "a.jpg").write_bytes(b"fake")
        _make_pdf(root / "manual.pdf", 25)

        result = sd.scan_docs(str(root))

        image_items = [i for i in result["items"] if i["type"] == "image"]
        assert image_items == [{"type": "image", "path": str((root / "a.jpg").resolve())}]
        pdf_items = [i for i in result["items"] if i["type"] == "pdf"]
        assert [i["pages"] for i in pdf_items] == ["1-20", "21-25"]
        assert "pages" not in image_items[0]
        assert result["warnings"] == []


def test_scan_docs_zip_input_paths_survive_after_return():
    # zip 입력 시 압축 해제된 임시 디렉터리가 함수 반환 후에도 정리되지 않아,
    # 매니페스트 경로들을 이후 단계에서 여전히 읽을 수 있는지 확인한다.
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp)
        img_bytes = b"fake image bytes"
        (src / "page1.jpg").write_bytes(img_bytes)
        _make_pdf(src / "manual.pdf", 12)

        zip_path = src / "docs.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.write(src / "page1.jpg", "page1.jpg")
            zf.write(src / "manual.pdf", "manual.pdf")

        result = sd.scan_docs(str(zip_path))

        assert len(result["items"]) == 2  # 1 image + 1 pdf chunk (12 pages <= 20)
        for item in result["items"]:
            assert Path(item["path"]).is_absolute()
            assert Path(item["path"]).exists()  # temp extract dir was NOT cleaned up


def test_scan_docs_corrupt_pdf_warns_not_crash():
    # 손상된 PDF는 예외로 전체를 중단시키지 않고 경고만 남기고 건너뛰는지 확인한다.
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "broken.pdf").write_bytes(b"not a real pdf")
        (root / "ok.jpg").write_bytes(b"fake")

        result = sd.scan_docs(str(root))

        assert result["items"] == [
            {"type": "image", "path": str((root / "ok.jpg").resolve())}
        ]
        assert len(result["warnings"]) == 1
        assert "broken.pdf" in result["warnings"][0]


def test_scan_docs_raises_on_empty_folder():
    # 이미지/PDF가 하나도 없는 폴더는 RuntimeError로 실패하는지 확인한다.
    with tempfile.TemporaryDirectory() as tmp:
        try:
            sd.scan_docs(tmp)
            assert False, "expected RuntimeError"
        except RuntimeError as exc:
            assert "no image or PDF files found" in str(exc)


def test_scan_docs_raises_on_zip_with_no_matching_files():
    # 대상 확장자가 없는 zip도 동일하게 RuntimeError로 실패하는지 확인한다.
    with tempfile.TemporaryDirectory() as tmp:
        zip_path = Path(tmp) / "empty.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("readme.txt", "no scans here")
        try:
            sd.scan_docs(str(zip_path))
            assert False, "expected RuntimeError"
        except RuntimeError as exc:
            assert "no image or PDF files found" in str(exc)


def test_scan_docs_raises_on_missing_path():
    # 존재하지 않는 경로를 주면 RuntimeError로 실패하는지 확인한다.
    try:
        sd.scan_docs("/no/such/path/exists")
        assert False, "expected RuntimeError"
    except RuntimeError as exc:
        assert "path not found" in str(exc)


def test_scan_docs_rejects_zip_slip():
    # zip-slip 공격("../" 경로)이 담긴 zip 항목을 거부하는지 확인한다.
    with tempfile.TemporaryDirectory() as tmp:
        zip_path = Path(tmp) / "evil.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("../evil.jpg", "fake")
        try:
            sd.scan_docs(str(zip_path))
            assert False, "expected RuntimeError"
        except RuntimeError as exc:
            assert "unsafe zip entry" in str(exc)


def test_scan_docs_item_cap_truncates_and_warns():
    # MAX_ITEMS 한도를 넘는 파일은 잘라내고 경고를 남기는지 확인한다.
    original_max = sd.MAX_ITEMS
    try:
        sd.MAX_ITEMS = 3
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for i in range(5):
                (root / f"page{i}.jpg").write_bytes(b"fake")

            result = sd.scan_docs(str(root))

            assert len(result["items"]) == 3
            assert any("item cap" in w for w in result["warnings"])
    finally:
        sd.MAX_ITEMS = original_max


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print(f"\n{len(tests)} tests passed.")

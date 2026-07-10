#!/usr/bin/env python3
"""촬영/스캔된 매뉴얼 페이지(이미지/PDF)가 담긴 폴더나 zip을 스캔해서,
비전 기반 FAQ 추출용 읽기 매니페스트를 생성한다 — OCR은 사용하지 않는다.
이후 에이전트 단계에서 매니페스트의 각 항목 경로(PDF는 페이지 범위도)를
Read 도구로 직접 호출해 소비한다.

실행: python3 src/scripts/scan_docs.py <path> [--output PATH]
"""
import argparse
import sys
import tempfile
import zipfile
from pathlib import Path

import pypdf

from _cli_common import run_and_report

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".gif"}
PDF_EXTENSIONS = {".pdf"}
SCAN_EXTENSIONS = IMAGE_EXTENSIONS | PDF_EXTENSIONS
PDF_CHUNK_SIZE = 20  # Read 도구가 한 번에 읽을 수 있는 최대 페이지 수

# ponytail: 매니페스트 항목 수에 상한을 둔다(이미지 1개 = 항목 1개, PDF
# 페이지-청크 1개 = 항목 1개). 거대한 폴더/zip이 이후 에이전트의 Read 반복
# 처리를 폭주시키지 않도록 하기 위함. 정상적인 매뉴얼 세트가 더 많은 항목을
# 필요로 하면 값을 올리면 되고, 사용자가 더 작은 하위 집합으로 다시 실행할
# 수도 있다.
MAX_ITEMS = 200

# ponytail: zip 압축 해제 후 총 크기에 상한을 둔다(zip-bomb 방지) — 신뢰할 수
# 없는 zip 입력이며, transcribe.py의 파일별 크기 제한과 같은 취지다.
# 정상적인 스캔 매뉴얼이 이 값을 자주 초과하면 올리면 된다.
MAX_UNCOMPRESSED_BYTES = 500 * 1024 * 1024


def _is_macos_resource_fork(path: Path) -> bool:
    """macOS Finder가 zip 압축 시 끼워 넣는 부산물 파일(.DS_Store, ._*, __MACOSX)인지 확인한다."""
    return path.name == ".DS_Store" or path.name.startswith("._") or "__MACOSX" in path.parts


def _discover_files(root: Path) -> list:
    """root 아래에서 이미지/PDF 확장자 파일만(macOS 부산물 제외) 찾아 정렬된 목록으로 반환한다."""
    return sorted(
        p for p in root.rglob("*")
        if p.is_file() and not _is_macos_resource_fork(p) and p.suffix.lower() in SCAN_EXTENSIONS
    )


def _safe_extract(zf: zipfile.ZipFile, extract_dir: Path) -> None:
    """zip-slip(CWE-22) 방지와 압축 해제 용량 제한을 적용한 뒤 안전하게 압축을 푼다."""
    # ponytail: zip-slip 방지 — src/scripts/transcribe.py의 _safe_extract와 동일한
    # 방식이다; zip 항목은 신뢰할 수 없는 사용자 입력이고, extractall()만으로는
    # "../" 경로가 extract_dir 밖으로 빠져나가는 것을 막지 못한다.
    resolved_root = extract_dir.resolve()
    total_size = 0
    for info in zf.infolist():
        target = (extract_dir / info.filename).resolve()
        if not (target == resolved_root or resolved_root in target.parents):
            raise RuntimeError(f"unsafe zip entry path: {info.filename}")
        total_size += info.file_size
    if total_size > MAX_UNCOMPRESSED_BYTES:
        raise RuntimeError(
            f"zip too large uncompressed ({total_size} bytes > {MAX_UNCOMPRESSED_BYTES})"
        )
    zf.extractall(extract_dir)


def _chunk_pages(page_count: int, chunk_size: int = PDF_CHUNK_SIZE) -> list:
    """1부터 시작하는 페이지 번호를 최대 chunk_size 페이지씩 연속 구간으로 나눈다."""
    ranges = []
    start = 1
    while start <= page_count:
        end = min(start + chunk_size - 1, page_count)
        ranges.append(str(start) if end == start else f"{start}-{end}")
        start = end + 1
    return ranges


def _pdf_items(path: Path, warnings: list) -> list:
    """PDF 하나를 페이지 청크 단위의 매니페스트 항목들로 변환한다. 읽기 실패 시 경고만 남기고 빈 목록을 반환한다."""
    try:
        reader = pypdf.PdfReader(str(path))
        page_count = len(reader.pages)
    except Exception as exc:
        # ponytail: 넓은 except는 의도적이며 이 파일 하나로 범위를 한정한다 —
        # pypdf는 손상되거나 암호화된 PDF에서 여러 종류의 예외를 던지므로,
        # 이는 항목 단위의 경계 처리(transcribe.py의 파일별 디코딩 처리와
        # 동일한 패턴)이지, 최상위에서 예외를 통째로 삼키는 것이 아니다.
        warnings.append(f"{path.name}: unreadable PDF ({exc})")
        return []
    return [
        {"type": "pdf", "path": str(path.resolve()), "pages": pages}
        for pages in _chunk_pages(page_count)
    ]


def scan_docs(input_path: str) -> dict:
    """폴더 또는 zip 경로를 스캔해 이미지/PDF 매니페스트(items)와 경고(warnings)를 만든다."""
    items, warnings = [], []
    p = Path(input_path)

    if not p.exists():
        raise RuntimeError(f"path not found: {input_path}")

    if p.is_file() and p.suffix.lower() == ".zip":
        # ponytail: transcribe.py의 extract_dir과 달리 이 디렉터리는 정리하지
        # 않는다 — 이 스크립트가 끝난 뒤에도 매니페스트의 경로들을 이후
        # 에이전트 단계가 Read로 읽을 수 있어야 하기 때문. 어차피 임시 /tmp라
        # 남겨둬도 문제없다.
        extract_dir = Path(tempfile.mkdtemp(prefix="faqtory_docs_"))
        with zipfile.ZipFile(input_path) as zf:
            _safe_extract(zf, extract_dir)
        root = extract_dir
    elif p.is_dir():
        root = p
    else:
        raise RuntimeError(f"path must be a folder or a .zip file: {input_path}")

    files = _discover_files(root)
    if not files:
        raise RuntimeError(f"no image or PDF files found in {input_path}")

    capped = False
    for path in files:
        if len(items) >= MAX_ITEMS:
            capped = True
            break
        if path.suffix.lower() in PDF_EXTENSIONS:
            new_items = _pdf_items(path, warnings)
        else:
            new_items = [{"type": "image", "path": str(path.resolve())}]

        remaining = MAX_ITEMS - len(items)
        if len(new_items) > remaining:
            items.extend(new_items[:remaining])
            capped = True
            break
        items.extend(new_items)

    if capped:
        warnings.append(
            f"item cap ({MAX_ITEMS}) reached; some files were skipped. "
            "Re-run on a smaller subset to include them."
        )

    return {"items": items, "warnings": warnings}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Scan a folder or zip of manual images/PDFs and emit a reading manifest."
    )
    parser.add_argument("path", help="Folder or .zip path containing scanned manual pages")
    parser.add_argument("--output", default=None, help="Write JSON here instead of stdout")
    args = parser.parse_args()

    return run_and_report(lambda: scan_docs(args.path), args.output)


if __name__ == "__main__":
    sys.exit(main())

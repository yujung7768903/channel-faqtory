#!/usr/bin/env python3
"""Scan a folder or zip of photographed/scanned manual pages (images/PDFs) and
emit a reading manifest for vision-based FAQ extraction — no OCR. A later
agent step consumes the manifest by calling the Read tool directly on each
item's path (and page range, for PDFs).

Run: python3 scripts/scan_docs.py <path> [--output PATH]
"""
import argparse
import json
import sys
import tempfile
import zipfile
from pathlib import Path

import pypdf

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".gif"}
PDF_EXTENSIONS = {".pdf"}
SCAN_EXTENSIONS = IMAGE_EXTENSIONS | PDF_EXTENSIONS
PDF_CHUNK_SIZE = 20  # Read tool's max pages per call

# ponytail: hard cap on manifest items (each image = 1 item, each PDF
# page-chunk = 1 item) so a huge folder/zip doesn't blow up the later
# agent Read-loop. Raise this if a legitimate manual set needs more; the
# user can also re-run on a smaller subset in the meantime.
MAX_ITEMS = 200

# ponytail: cap total uncompressed zip size (zip-bomb guard) — untrusted
# zip input, mirrors the spirit of transcribe.py's per-file size discipline.
# Raise if legitimate scanned manuals routinely exceed this.
MAX_UNCOMPRESSED_BYTES = 500 * 1024 * 1024


def _is_macos_resource_fork(path: Path) -> bool:
    return path.name == ".DS_Store" or path.name.startswith("._") or "__MACOSX" in path.parts


def _discover_files(root: Path) -> list:
    return sorted(
        p for p in root.rglob("*")
        if p.is_file() and not _is_macos_resource_fork(p) and p.suffix.lower() in SCAN_EXTENSIONS
    )


def _safe_extract(zf: zipfile.ZipFile, extract_dir: Path) -> None:
    # ponytail: zip-slip guard (CWE-22) — mirrors scripts/transcribe.py's
    # _safe_extract; zip entries are untrusted user input and extractall()
    # alone follows "../" paths outside extract_dir.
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
    """Split 1-indexed page numbers into contiguous ranges of at most chunk_size pages."""
    ranges = []
    start = 1
    while start <= page_count:
        end = min(start + chunk_size - 1, page_count)
        ranges.append(str(start) if end == start else f"{start}-{end}")
        start = end + 1
    return ranges


def _pdf_items(path: Path, warnings: list) -> list:
    try:
        reader = pypdf.PdfReader(str(path))
        page_count = len(reader.pages)
    except Exception as exc:
        # ponytail: broad except is deliberate and scoped to one file —
        # pypdf surfaces corrupt/encrypted PDF failures through several
        # exception types, so this is a bounded per-item boundary catch
        # (same pattern as transcribe.py's per-file decode handling), not
        # a top-level swallow.
        warnings.append(f"{path.name}: unreadable PDF ({exc})")
        return []
    return [
        {"type": "pdf", "path": str(path.resolve()), "pages": pages}
        for pages in _chunk_pages(page_count)
    ]


def scan_docs(input_path: str) -> dict:
    items, warnings = [], []
    p = Path(input_path)

    if not p.exists():
        raise RuntimeError(f"path not found: {input_path}")

    if p.is_file() and p.suffix.lower() == ".zip":
        # ponytail: unlike transcribe.py's extract_dir, this one is NOT
        # cleaned up — the manifest's paths must still be Read-able by a
        # later agent step after this script exits. It's ephemeral /tmp,
        # fine to leave.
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

    try:
        result = scan_docs(args.path)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    output = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output)
    else:
        print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())

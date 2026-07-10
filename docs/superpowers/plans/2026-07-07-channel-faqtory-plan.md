# channel-faqtory Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** FAQ 관련 URL 하나를 입력하면 같은 도메인의 하위 페이지까지 수집해, 채널톡(Channel Talk) FAQ 일괄 등록용 엑셀 파일(들)을 자동 생성하는 Claude Code / Codex 겸용 플러그인을 만든다.

**Architecture:** 3단계 파이프라인. `src/scripts/crawl.py`(Playwright)가 결정론적으로 페이지를 수집하고, FAQ 추출(질문/답변 생성)은 별도 API 호출 없이 지금 세션을 실행 중인 에이전트가 `src/skills/faqtory/SKILL.md` 지침에 따라 직접 수행하며, `src/scripts/write_excel.py`(openpyxl)가 결정론적으로 공식 템플릿 형식의 엑셀 파일(들)을 생성한다. 같은 스크립트/스킬 세트를 `src/.claude-plugin/`과 `src/.codex-plugin/`이 각각의 매니페스트로 참조해 Claude Code와 Codex 양쪽에 배포한다.

**Tech Stack:** Python 3, Playwright(sync API, Chromium), openpyxl. 테스트 프레임워크 없음 — assert 기반 자가 점검 스크립트(`python3 tests/test_x.py`로 직접 실행).

## Global Constraints

- 신규 FAQ 등록 전용 — `id` 컬럼은 항상 빈 값 (기존 FAQ 덮어쓰기는 범위 밖, YAGNI)
- `question1`~`question11` 각 100자 이내, `answer` 500자 이내 — 에이전트가 처음부터 길이에 맞춰 요약해서 채우는 것이 기본 경로이며, 스크립트의 하드컷(`…` 말줄임)은 마지막 안전판일 뿐
- `question1`~`question3`은 항상 채움 (원문에 명시적 변형이 없어도 표현을 바꿔 paraphrase 생성), `question4`~`question11`은 원문에 실제 근거가 있을 때만 채움
- `answer`는 plaintext (html 형식 사용 안 함)
- `language`는 원문 언어 자동 감지 (ko/en/ja 등)
- `publishState` 기본값은 `"unpublished"` (사람 검토 없이 자동 생성되므로 안전한 기본값)
- 크롤링 범위: 시작 URL과 같은 도메인 + depth 1(시작 페이지에서 발견된 링크까지만), 최대 페이지 수 기본 30
- 각 페이지는 스크롤을 반복해(높이 변화 없을 때까지) 지연 로딩 콘텐츠까지 캡처
- 개별 서브페이지 실패는 스킵하고 나머지는 계속 진행, 시작 URL 자체 실패는 전체 중단
- 1,000행 초과 시 여러 개의 xlsx 파일로 분할 (`faq_upload_1.xlsx`, `faq_upload_2.xlsx`, ...)
- 추출된 FAQ가 0건이면 엑셀을 생성하지 않고 사용자에게 보고
- 사용자 검토 단계 없음 — 생성 직후 요약 리포트(생성 건수/스킵 페이지/하드컷 건수/파일 목록)를 항상 표시
- FAQ 추출에 별도 LLM API 호출 없음 (세션을 실행 중인 에이전트 자신이 수행 — API 키 불필요)

---

## Task 1: 엑셀 작성 스크립트 (`src/scripts/write_excel.py`)

**Files:**
- Create: `src/assets/faq_upload_template_ko.xlsx` (저장소 루트의 `faq_upload_template_ko.xlsx`를 이동)
- Create: `src/requirements.txt`
- Create: `src/scripts/write_excel.py`
- Test: `tests/test_write_excel.py`

**Interfaces:**
- Consumes: 없음 (첫 번째 태스크)
- Produces:
  - `truncate(text: str, max_len: int) -> str` — `max_len` 초과 시 `max_len - 1`자로 자르고 끝에 `…` 추가하는 하드컷 안전판
  - `entry_to_row(entry: dict) -> list` — `entry`는 `{"questions": list[str], "answer": str, "language": str(optional, default "ko"), "publishState": str(optional, default "unpublished")}`. 반환값은 15개 원소 리스트: `[id(None), language, question1..question11(부족분은 None), answer, publishState]`
  - `chunk_entries(entries: list[dict], size: int = 1000) -> list[list[dict]]` — `entries`를 `size` 단위로 분할, 빈 리스트 입력 시 빈 리스트 반환
  - `write_faq_files(entries: list[dict], template_path: str, output_prefix: str) -> list[str]` — 생성된 파일 경로 리스트 반환 (1개 청크면 `f"{output_prefix}.xlsx"`, 여러 개면 `f"{output_prefix}_1.xlsx"`, `f"{output_prefix}_2.xlsx"`, ...)
  - 상수: `HEADER`, `MAX_QUESTION_LEN = 100`, `MAX_ANSWER_LEN = 500`, `MAX_ROWS_PER_FILE = 1000`, `SHEET_NAME = "FAQs(Fix Me)"`
  - CLI: `python3 src/scripts/write_excel.py <entries_json_path> [--template PATH] [--output-prefix PREFIX]` — entries_json_path는 `entry` 딕셔너리들의 JSON 배열. 성공 시 stdout에 `{"files": [...], "count": N}` JSON 출력 후 exit 0. entries가 빈 배열이면 stderr에 메시지 출력 후 exit 1 (파일 생성 안 함).

- [ ] **Step 1: 디렉터리 준비 및 템플릿 이동**

```bash
mkdir -p assets scripts tests
git mv faq_upload_template_ko.xlsx src/assets/faq_upload_template_ko.xlsx
```

- [ ] **Step 2: src/requirements.txt 작성**

```
openpyxl>=3.1
playwright>=1.40
```

- [ ] **Step 3: openpyxl 설치**

Run: `python3 -m pip install openpyxl`
Expected: `Successfully installed openpyxl-...` (이미 설치돼 있으면 `Requirement already satisfied`)

- [ ] **Step 4: 순수 함수(truncate/entry_to_row/chunk_entries)에 대한 실패하는 테스트 작성**

`tests/test_write_excel.py` 생성:

```python
"""Assert-based self-check for src/scripts/write_excel.py.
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
```

- [ ] **Step 5: 테스트 실행하여 실패 확인**

Run: `python3 tests/test_write_excel.py`
Expected: `ModuleNotFoundError: No module named 'write_excel'` (아직 `src/scripts/write_excel.py`가 없으므로)

- [ ] **Step 6: src/scripts/write_excel.py 구현**

```python
#!/usr/bin/env python3
"""Write channel-talk FAQ bulk-upload excel file(s) from structured FAQ entries JSON.

Run: python3 src/scripts/write_excel.py <entries_json_path> [--template PATH] [--output-prefix PREFIX]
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


def entry_to_row(entry: dict) -> list:
    questions = [truncate(q, MAX_QUESTION_LEN) for q in entry.get("questions", [])]
    questions = questions[:QUESTION_COLS]
    questions += [None] * (QUESTION_COLS - len(questions))
    return (
        [None]  # id: 항상 빈 값 (신규 등록 전용)
        + [entry.get("language", "ko")]
        + questions
        + [truncate(entry.get("answer", ""), MAX_ANSWER_LEN)]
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
```

- [ ] **Step 7: 테스트 실행하여 통과 확인**

Run: `python3 tests/test_write_excel.py`
Expected: 7개 테스트 모두 `PASS ...` 출력 후 `7 tests passed.`

- [ ] **Step 8: 커밋**

```bash
git add src/assets/faq_upload_template_ko.xlsx src/requirements.txt src/scripts/write_excel.py tests/test_write_excel.py
git commit -m "feat: add excel writer for channel talk FAQ bulk upload template"
```

---

## Task 2: 크롤러 스크립트 (`src/scripts/crawl.py`)

**Files:**
- Modify: `src/requirements.txt`
- Create: `src/scripts/crawl.py`
- Create: `tests/fixtures/crawl_site/index.html`
- Create: `tests/fixtures/crawl_site/sub.html`
- Test: `tests/test_crawl.py`

**Interfaces:**
- Consumes: 없음 (Task 1과 독립적)
- Produces:
  - `crawl(start_url: str, max_pages: int = 30) -> dict` — 반환값 `{"pages": [{"url": str, "title": str, "text": str}, ...], "warnings": [str, ...]}`. 시작 URL 로딩 실패 시 `RuntimeError` 발생
  - CLI: `python3 src/scripts/crawl.py <url> [--max-pages N] [--output PATH]` — `--output` 지정 시 해당 파일에 JSON 저장, 미지정 시 stdout에 출력. 시작 URL 실패 시 stderr 메시지 후 exit 1
  - 상수: `DEFAULT_MAX_PAGES = 30`

- [ ] **Step 1: src/requirements.txt에 playwright 반영 확인 (Task 1에서 이미 추가됨)**

`src/requirements.txt` 최종 내용:

```
openpyxl>=3.1
playwright>=1.40
```

- [ ] **Step 2: Playwright 설치**

Run:
```bash
python3 -m pip install playwright
python3 -m playwright install chromium
```
Expected: 마지막 줄에 `Chromium ... downloaded to ...` (이미 설치돼 있으면 다운로드 스킵 메시지)

- [ ] **Step 3: 로컬 fixture 페이지 작성**

`tests/fixtures/crawl_site/index.html`:

```html
<!DOCTYPE html>
<html>
<head><title>FAQ 홈</title></head>
<body>
<p>배송은 언제 되나요? 3일 내 발송됩니다.</p>
<a href="sub.html">교환 안내</a>
<a href="https://example.com/external">외부 링크</a>
<div id="lazy"></div>
<div style="height:2000px"></div>
<script>
window.addEventListener('scroll', function () {
  if (window.scrollY + window.innerHeight >= document.body.scrollHeight - 5) {
    document.getElementById('lazy').innerText = '지연 로딩된 콘텐츠: 스크롤해야 보입니다.';
  }
});
</script>
</body>
</html>
```

`tests/fixtures/crawl_site/sub.html`:

```html
<!DOCTYPE html>
<html>
<head><title>교환 안내</title></head>
<body>
<p>교환은 구매 후 14일 이내 가능합니다.</p>
</body>
</html>
```

- [ ] **Step 4: 실패하는 테스트 작성**

`tests/test_crawl.py` 생성:

```python
"""Assert-based self-check for src/scripts/crawl.py.
Requires: python3 -m playwright install chromium
Run: python3 tests/test_crawl.py
"""
import http.server
import os
import sys
import threading

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import crawl as cr

FIXTURES_DIR = os.path.join(os.path.dirname(__file__), "fixtures", "crawl_site")


def _start_server():
    def handler(*args, **kwargs):
        return http.server.SimpleHTTPRequestHandler(*args, directory=FIXTURES_DIR, **kwargs)

    httpd = http.server.HTTPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, port


def test_crawl_follows_depth1_same_domain_and_captures_scroll_content():
    httpd, port = _start_server()
    try:
        base = f"http://127.0.0.1:{port}"
        result = cr.crawl(f"{base}/index.html", max_pages=10)
        urls = [p["url"] for p in result["pages"]]

        assert f"{base}/index.html" in urls
        assert f"{base}/sub.html" in urls
        assert not any("example.com" in u for u in urls)
        assert len(result["pages"]) == 2

        index_page = next(p for p in result["pages"] if p["url"].endswith("index.html"))
        assert "지연 로딩된 콘텐츠" in index_page["text"]
    finally:
        httpd.shutdown()


def test_crawl_respects_max_pages():
    httpd, port = _start_server()
    try:
        result = cr.crawl(f"http://127.0.0.1:{port}/index.html", max_pages=1)
        assert len(result["pages"]) == 1
        assert any("max_pages" in w for w in result["warnings"])
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print(f"\n{len(tests)} tests passed.")
```

- [ ] **Step 5: 테스트 실행하여 실패 확인**

Run: `python3 tests/test_crawl.py`
Expected: `ModuleNotFoundError: No module named 'crawl'` (아직 `src/scripts/crawl.py`가 없으므로)

- [ ] **Step 6: src/scripts/crawl.py 구현**

```python
#!/usr/bin/env python3
"""Crawl a start URL (same domain, depth 1) with scroll-triggered lazy-load capture.

Run: python3 src/scripts/crawl.py <url> [--max-pages N] [--output PATH]
"""
import argparse
import json
import sys
from urllib.parse import urljoin, urlparse

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

DEFAULT_MAX_PAGES = 30
SCROLL_MAX_ITERATIONS = 20
SCROLL_WAIT_MS = 300
NAV_TIMEOUT_MS = 15000


def _same_domain(url: str, base_netloc: str) -> bool:
    return urlparse(url).netloc == base_netloc


def _collect_links(page, base_url: str, base_netloc: str) -> list:
    hrefs = page.eval_on_selector_all(
        "a[href]", "els => els.map(e => e.getAttribute('href'))"
    )
    links = []
    seen = set()
    for href in hrefs:
        if not href or href.startswith(("#", "mailto:", "javascript:")):
            continue
        absolute = urljoin(base_url, href).split("#")[0]
        if absolute in seen or absolute == base_url:
            continue
        if not _same_domain(absolute, base_netloc):
            continue
        seen.add(absolute)
        links.append(absolute)
    return links


def _scroll_to_bottom(page) -> None:
    last_height = page.evaluate("document.body.scrollHeight")
    for _ in range(SCROLL_MAX_ITERATIONS):
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(SCROLL_WAIT_MS)
        new_height = page.evaluate("document.body.scrollHeight")
        if new_height == last_height:
            break
        last_height = new_height


def _extract_page(page, url: str) -> dict:
    page.goto(url, timeout=NAV_TIMEOUT_MS, wait_until="domcontentloaded")
    _scroll_to_bottom(page)
    return {"url": url, "title": page.title(), "text": page.inner_text("body")}


def crawl(start_url: str, max_pages: int = DEFAULT_MAX_PAGES) -> dict:
    base_netloc = urlparse(start_url).netloc
    pages = []
    warnings = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        try:
            first = _extract_page(page, start_url)
        except PlaywrightTimeoutError as exc:
            browser.close()
            raise RuntimeError(f"failed to load start URL {start_url}: {exc}") from exc
        pages.append(first)

        links = _collect_links(page, start_url, base_netloc)
        for link in links:
            if len(pages) >= max_pages:
                warnings.append(f"max_pages ({max_pages}) reached; stopped before {link}")
                break
            try:
                pages.append(_extract_page(page, link))
            except PlaywrightTimeoutError as exc:
                warnings.append(f"skipped {link}: {exc}")
        browser.close()
    return {"pages": pages, "warnings": warnings}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Crawl an FAQ URL (same domain, depth 1, scroll-aware)."
    )
    parser.add_argument("url")
    parser.add_argument("--max-pages", type=int, default=DEFAULT_MAX_PAGES)
    parser.add_argument("--output", default=None, help="Write JSON here instead of stdout")
    args = parser.parse_args()

    try:
        result = crawl(args.url, args.max_pages)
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
```

- [ ] **Step 7: 테스트 실행하여 통과 확인**

Run: `python3 tests/test_crawl.py`
Expected: 2개 테스트 모두 `PASS ...` 출력 후 `2 tests passed.`

- [ ] **Step 8: 커밋**

```bash
git add src/requirements.txt src/scripts/crawl.py tests/test_crawl.py tests/fixtures
git commit -m "feat: add same-domain depth-1 scroll-aware crawler"
```

---

## Task 3: Claude Code / Codex 플러그인 패키징

**Files:**
- Create: `.claude-plugin/marketplace.json`
- Create: `src/.claude-plugin/plugin.json`
- Create: `src/.codex-plugin/plugin.json`
- Create: `src/skills/faqtory/SKILL.md`
- Create: `README.md`

**Interfaces:**
- Consumes: Task 1의 `src/scripts/write_excel.py` CLI (`python3 src/scripts/write_excel.py <entries_json> --template PATH --output-prefix PREFIX`), Task 2의 `src/scripts/crawl.py` CLI (`python3 src/scripts/crawl.py <url> --output PATH`)
- Produces: 설치 가능한 플러그인 디렉터리 구조 (다른 태스크가 이 결과를 소비하지 않음 — 최종 배포 산출물)

- [ ] **Step 1: `.claude-plugin/marketplace.json` 작성**

```json
{
  "$schema": "https://anthropic.com/claude-code/marketplace.schema.json",
  "name": "channel-faqtory",
  "description": "채널톡 FAQ 일괄 등록용 엑셀 생성 플러그인",
  "owner": {
    "name": "yujung7768903"
  },
  "plugins": [
    {
      "name": "channel-faqtory",
      "description": "FAQ URL을 입력하면 페이지(및 하위 페이지)를 수집해 채널톡(Channel Talk) FAQ 일괄 등록용 엑셀 파일을 생성합니다.",
      "source": "./",
      "category": "productivity"
    }
  ]
}
```

- [ ] **Step 2: `src/.claude-plugin/plugin.json` 작성**

```json
{
  "name": "channel-faqtory",
  "version": "0.1.0",
  "description": "FAQ URL을 입력하면 페이지(및 하위 페이지)를 수집해 채널톡(Channel Talk) FAQ 일괄 등록용 엑셀 파일을 생성합니다.",
  "author": {
    "name": "yujung7768903"
  }
}
```

- [ ] **Step 3: `src/.codex-plugin/plugin.json` 작성**

```json
{
  "name": "channel-faqtory",
  "version": "0.1.0",
  "description": "FAQ URL을 입력하면 페이지(및 하위 페이지)를 수집해 채널톡(Channel Talk) FAQ 일괄 등록용 엑셀 파일을 생성합니다.",
  "skills": "./skills/",
  "interface": {
    "displayName": "Channel FAQtory",
    "shortDescription": "FAQ URL → 채널톡 일괄등록 엑셀 생성",
    "longDescription": "FAQ 관련 URL을 입력하면 같은 도메인의 하위 페이지까지 수집하고, 채널톡(Channel Talk) FAQ 일괄 등록 템플릿 형식의 엑셀 파일을 자동 생성합니다.",
    "developerName": "yujung7768903",
    "category": "Developer Tools",
    "capabilities": ["Instructions"],
    "defaultPrompt": [
      "이 URL로 채널톡 FAQ 엑셀 만들어줘: <url>"
    ]
  }
}
```

- [ ] **Step 4: 매니페스트 JSON 유효성 확인**

Run:
```bash
python3 -c "
import json
for f in ['.claude-plugin/marketplace.json', 'src/.claude-plugin/plugin.json', 'src/.codex-plugin/plugin.json']:
    json.load(open(f, encoding='utf-8'))
print('OK')
"
```
Expected: `OK`

- [ ] **Step 5: `src/skills/faqtory/SKILL.md` 작성**

```markdown
---
name: faqtory
description: FAQ URL을 입력하면 페이지(및 하위 페이지)를 수집해 채널톡(Channel Talk) FAQ 일괄 등록용 엑셀 파일을 생성합니다.
---

# channel-faqtory

FAQ 관련 URL 하나로 채널톡 FAQ 일괄 등록용 엑셀 파일을 자동 생성합니다.

## Instructions

1. **플러그인 루트 찾기**

```bash
PLUGIN_ROOT=""
for d in "$CLAUDE_PLUGIN_ROOT" \
         "$HOME/.codex/plugins/cache"/*/channel-faqtory/*/ \
         "$HOME/.claude/plugins/cache"/*/channel-faqtory/*/; do
  [ -n "$d" ] && [ -d "$d/scripts" ] && PLUGIN_ROOT="$d" && break
done
[ -z "$PLUGIN_ROOT" ] && { echo "[Error] channel-faqtory plugin root not found."; exit 1; }
```

2. **URL 크롤링** (같은 도메인, depth 1, 스크롤 로딩 포함, 최대 30페이지)

```bash
python3 "$PLUGIN_ROOT/scripts/crawl.py" "<사용자가 입력한 URL>" --output /tmp/faqtory_pages.json
```

- 종료 코드가 0이 아니면 사용자에게 실패를 보고하고 중단하세요 (엑셀을 생성하지 마세요).
- 결과 JSON의 `warnings` 배열에 담긴 스킵된 페이지는 최종 요약에 포함하세요.

3. **FAQ 추출** (에이전트 스스로 수행 — 코드 아님)

`/tmp/faqtory_pages.json`의 각 `pages[].text`를 읽고, 다음 규칙으로 FAQ 항목을 만드세요:

- `question1`: 대표 질문 (필수, 100자 이내로 요약)
- `question2`, `question3`: 원문에 명시적 변형이 없어도 표현을 다르게 바꿔 paraphrase로 항상 채움 (각 100자 이내)
- `question4`~`question11`: 원문에 실제 근거(다른 표현의 질문)가 있는 경우에만 채움, 없으면 비움 — 지어내지 마세요
- `answer`: plaintext, 원문 의미를 보존하며 500자 이내로 요약 (자르지 말고 처음부터 길이에 맞게 요약)
- `language`: 원문 언어를 자동 감지해 ISO 639-1 코드로 채움 (ko/en/ja 등)
- `publishState`: 항상 `"unpublished"` (사람 검토 전 자동 공개 방지)
- 여러 페이지에서 동일/유사한 질문은 하나로 합치세요 (중복 제거)

추출한 각 항목을 `{"questions": [...], "answer": "...", "language": "...", "publishState": "unpublished"}` 형태의 JSON 배열로 만들어 `/tmp/faqtory_entries.json`에 저장하세요.

추출된 FAQ가 0건이면 사용자에게 보고하고 4단계를 건너뛰세요 (빈 엑셀을 생성하지 마세요).

4. **엑셀 생성**

```bash
python3 "$PLUGIN_ROOT/scripts/write_excel.py" /tmp/faqtory_entries.json \
  --template "$PLUGIN_ROOT/assets/faq_upload_template_ko.xlsx" \
  --output-prefix ./faq_upload
```

- 1,000행 초과 시 자동으로 여러 파일(`faq_upload_1.xlsx`, `faq_upload_2.xlsx`, ...)로 분할됩니다.
- 표준출력의 JSON(`{"files": [...], "count": N}`)을 파싱해 생성된 파일 목록을 확인하세요.

5. **요약 보고**

생성된 FAQ 수, 생성된 파일 목록, 스킵된 페이지 수, (있다면) 하드컷 발생 건수를 사용자에게 보고하세요.
```

- [ ] **Step 6: README.md 작성**

```markdown
# channel-faqtory

FAQ 관련 URL 하나로 채널톡(Channel Talk) FAQ 일괄 등록용 엑셀 파일을 자동 생성하는 Claude Code / Codex 겸용 플러그인입니다.

## 설치 요구사항

```bash
python3 -m pip install -r src/requirements.txt
python3 -m playwright install chromium
```

## 사용법

- **Claude Code**: 이 플러그인을 설치한 뒤 `/faqtory <url>` 형태로 호출하거나, "이 URL로 채널톡 FAQ 엑셀 만들어줘: <url>"과 같이 요청하세요.
- **Codex**: 동일한 `src/skills/faqtory` 스킬을 참조합니다. "이 URL로 채널톡 FAQ 엑셀 만들어줘: <url>"과 같이 요청하세요.

## 동작 방식

1. `src/scripts/crawl.py`가 입력 URL과 같은 도메인의 depth-1 하위 페이지까지, 스크롤로 지연 로딩되는 콘텐츠까지 수집합니다 (최대 30페이지).
2. 에이전트가 수집된 텍스트를 읽고 채널톡 FAQ 템플릿 규칙에 맞춰 질문/답변을 만듭니다.
3. `src/scripts/write_excel.py`가 공식 템플릿(`src/assets/faq_upload_template_ko.xlsx`) 형식으로 엑셀 파일을 생성합니다. 1,000행을 넘으면 여러 파일로 나눕니다.

신규 FAQ 등록 전용이며(`id` 컬럼은 항상 빈 값), 생성 직후 사용자 검토 없이 파일을 만들고 요약 리포트를 보여줍니다.
```

- [ ] **Step 7: 커밋**

```bash
git add src/.claude-plugin src/.codex-plugin src/skills README.md
git commit -m "feat: package channel-faqtory as Claude Code and Codex plugin"
```

---

## Self-Review Notes

- **Spec 커버리지**: 목적/범위(Task 3 README+SKILL), 아키텍처 3단계(Task 1/2/3), 플러그인 패키징(Task 3), 오류 처리(crawl.py의 RuntimeError·warnings, write_excel.py의 빈 entries 처리, SKILL.md의 실패 시 중단 지침), 테스트(Task 1/2의 assert 기반 스크립트) — 모두 태스크로 커버됨. `id` 덮어쓰기 기능은 스펙상 범위 밖으로 명시했으므로 태스크 없음(의도된 누락).
- **Placeholder 스캔**: 모든 스텝에 완전한 코드/명령/기대 출력 포함, "TODO"/"나중에 구현" 없음.
- **타입/시그니처 일관성**: `entry_to_row`가 사용하는 `entry` 딕셔너리 스키마(`questions`/`answer`/`language`/`publishState`)가 Task 1 테스트, `write_faq_files`, SKILL.md의 3단계 출력 형식(`/tmp/faqtory_entries.json`)에서 모두 동일하게 사용됨. `crawl()`의 반환 스키마(`pages`/`warnings`)가 SKILL.md 2단계 설명과 일치.

---

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-07-07-channel-faqtory-plan.md`. Two execution options:

1. **Subagent-Driven (recommended)** - 태스크마다 새 서브에이전트를 띄워 구현, 태스크 사이마다 리뷰, 빠른 반복
2. **Inline Execution** - 이 세션에서 executing-plans로 배치 실행, 체크포인트마다 리뷰

Which approach?

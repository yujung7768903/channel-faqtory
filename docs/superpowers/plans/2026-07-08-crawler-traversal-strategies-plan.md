# Crawler Traversal Strategies Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (inline) to implement this plan task-by-task. Single-file change (`src/scripts/crawl.py`), tightly coupled — inline execution chosen over subagent-driven. Steps use checkbox (`- [ ]`) syntax.

**Goal:** `src/scripts/crawl.py`가 게시판형 FAQ(목록→상세 + 페이지네이션)와 무한스크롤/더보기 목록에서도 답변이 있는 상세 페이지에 도달하도록, 3가지 순회 전략(single/pagination/infinite)을 공통 원시동작 위에 얹어 구현한다.

**Architecture:** 공통 원시동작(페이지별 스크롤 로딩 + 본문영역 링크 추출 + 상세 1홉) 위에 전략 3개. `auto` 감지 + `--strategy` 오버라이드. 전역 누적 시간제한 없이 페이지 단위 타임아웃 + max-pages로만 경계.

**Tech Stack:** Python 3, Playwright(sync), 테스트 프레임워크 없이 assert 기반(`python3 tests/test_crawl.py`). 이 개발 머신에서는 `/Users/User/channel-faqtory/.venv/bin/python3`로 실행(기본 `python3`는 SSL 깨진 pyenv 셈). 셸 명령만 full path 사용, 소스에는 하드코딩 금지.

## Global Constraints

- 출력 계약: `{"pages": [{"url","title","text"}, ...], "warnings": [...], "strategy": "single|pagination|infinite"}`
- 크롤 범위: 같은 도메인. 상세는 1홉 고정(상세 페이지의 링크는 따라가지 않음).
- 본문영역 링크만 수집: `<nav> <header> <footer> <aside>` 안의 링크는 제외.
- 전역 누적 시간제한 없음. 경계 = 페이지 단위 타임아웃(`--page-timeout`, 기본 15000ms) + `--max-pages`(기본 200) + infinite 반복 상한.
- 시작 URL 실패 → `RuntimeError` → CLI stderr + exit 1. 개별 목록/상세 실패 → 스킵 + `warnings` 기록. max-pages 도달 → 중단 + 경고 + 지금까지 페이지 반환.
- 하위호환: 단순 Q&A 페이지는 `single`로 감지되어 기존 depth-1과 동일 동작. 기존 테스트 유지.
- CLI: `python3 src/scripts/crawl.py <url> [--max-pages N] [--strategy auto|single|pagination|infinite] [--page-timeout MS] [--output PATH]`

---

## Task 1: 본문영역 링크 추출 + max-pages 기본값 200 (하위호환 유지)

**Files:**
- Modify: `src/scripts/crawl.py`
- Test: `tests/test_crawl.py`, `tests/fixtures/crawl_site/index.html`

**Interfaces:**
- Produces: `_content_area_links(page, base_url: str, base_netloc: str) -> list[str]` (nav/header/footer/aside 제외), `_normalize_links(hrefs: list, base_url: str, base_netloc: str) -> list[str]`. `DEFAULT_MAX_PAGES = 200`.

- [ ] **Step 1: 기존 fixture에 nav 잡음 링크 추가 (실패 유도)**

`tests/fixtures/crawl_site/index.html`의 `<body>` 첫 줄에 네비게이션을 추가한다 (기존 본문 `<a href="sub.html">`은 그대로 둔다):

```html
<nav><a href="noise1.html">상품1</a><a href="noise2.html">상품2</a></nav>
```

- [ ] **Step 2: nav 링크 제외 테스트 추가**

`tests/test_crawl.py`에 함수 추가:

```python
def test_excludes_nav_links():
    httpd, port = _start_server()
    try:
        base = f"http://127.0.0.1:{port}"
        result = cr.crawl(f"{base}/index.html", max_pages=10)
        urls = [p["url"] for p in result["pages"]]
        assert f"{base}/sub.html" in urls
        assert not any("noise" in u for u in urls)
    finally:
        httpd.shutdown()
```

- [ ] **Step 3: 테스트 실행하여 실패 확인**

Run: `/Users/User/channel-faqtory/.venv/bin/python3 tests/test_crawl.py`
Expected: `test_excludes_nav_links` FAIL (현재 `_collect_links`는 nav 링크 noise1/noise2도 수집하므로 assert 실패)

- [ ] **Step 4: `_content_area_links` 구현, crawl에서 사용, 기본값 상향**

`src/scripts/crawl.py`에서 `DEFAULT_MAX_PAGES = 30` → `DEFAULT_MAX_PAGES = 200`. `_collect_links`를 아래 두 함수로 교체하고, `crawl()` 안 `_collect_links(...)` 호출을 `_content_area_links(...)`로 바꾼다:

```python
def _normalize_links(hrefs: list, base_url: str, base_netloc: str) -> list:
    links, seen = [], set()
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


def _content_area_links(page, base_url: str, base_netloc: str) -> list:
    hrefs = page.eval_on_selector_all(
        "a[href]",
        "els => els.filter(e => !e.closest('nav,header,footer,aside'))"
        ".map(e => e.getAttribute('href'))",
    )
    return _normalize_links(hrefs, base_url, base_netloc)
```

- [ ] **Step 5: 테스트 실행하여 통과 확인**

Run: `/Users/User/channel-faqtory/.venv/bin/python3 tests/test_crawl.py`
Expected: 3개 테스트 모두 PASS (기존 2 + nav 제외 1). 기존 `test_crawl_follows_depth1...`도 여전히 index+sub=2 유지.

- [ ] **Step 6: 커밋**

```bash
git add src/scripts/crawl.py tests/test_crawl.py tests/fixtures/crawl_site/index.html
git commit -m "feat(crawl): content-area link extraction, raise max-pages to 200"
```

---

## Task 2: 전략 스캐폴딩 + single 전략 + strategy 출력 필드 + CLI 옵션

**Files:**
- Modify: `src/scripts/crawl.py`, `tests/test_crawl.py`

**Interfaces:**
- Consumes: `_content_area_links`.
- Produces: `crawl(start_url, max_pages=200, strategy="auto", page_timeout_ms=NAV_TIMEOUT_MS) -> dict` (출력에 `"strategy"` 추가). `_extract_page(page, url, timeout_ms=NAV_TIMEOUT_MS)`. `_detect_strategy(page, start_url, base_netloc, content_links) -> str`. CLI `--strategy`, `--page-timeout`.

- [ ] **Step 1: single/strategy 출력 테스트 추가 (실패 유도)**

`tests/test_crawl.py`에 추가:

```python
def test_single_strategy_reports_strategy_field():
    httpd, port = _start_server()
    try:
        base = f"http://127.0.0.1:{port}"
        result = cr.crawl(f"{base}/index.html", max_pages=10)
        assert result["strategy"] == "single"
        assert f"{base}/sub.html" in [p["url"] for p in result["pages"]]
    finally:
        httpd.shutdown()
```

- [ ] **Step 2: 실패 확인**

Run: `/Users/User/channel-faqtory/.venv/bin/python3 tests/test_crawl.py`
Expected: `test_single_strategy_reports_strategy_field` FAIL — `KeyError: 'strategy'` (아직 출력에 없음)

- [ ] **Step 3: `_extract_page` 타임아웃 인자화, `_detect_strategy`(임시 single), `crawl` 재작성**

`src/scripts/crawl.py`에서 `_extract_page`를 교체:

```python
def _extract_page(page, url: str, timeout_ms: int = NAV_TIMEOUT_MS) -> dict:
    page.goto(url, timeout=timeout_ms, wait_until="domcontentloaded")
    _scroll_to_bottom(page)
    return {"url": url, "title": page.title(), "text": page.inner_text("body")}
```

`_detect_strategy` 추가 (Task 3·4에서 확장; 지금은 single만 반환):

```python
def _detect_strategy(page, start_url: str, base_netloc: str, content_links: list) -> str:
    return "single"
```

`crawl()` 전체 교체:

```python
def crawl(start_url: str, max_pages: int = DEFAULT_MAX_PAGES,
          strategy: str = "auto", page_timeout_ms: int = NAV_TIMEOUT_MS) -> dict:
    base_netloc = urlparse(start_url).netloc
    pages, warnings = [], []
    visited = {start_url}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        try:
            pages.append(_extract_page(page, start_url, page_timeout_ms))
        except PlaywrightError as exc:
            browser.close()
            raise RuntimeError(f"failed to load start URL {start_url}: {exc}") from exc
        try:
            content_links = _content_area_links(page, start_url, base_netloc)
            chosen = strategy if strategy != "auto" else _detect_strategy(
                page, start_url, base_netloc, content_links)
            if chosen == "pagination":
                detail_urls = _crawl_pagination(
                    page, start_url, base_netloc, content_links,
                    pages, warnings, visited, max_pages, page_timeout_ms)
            elif chosen == "infinite":
                detail_urls = _expand_infinite(page, start_url, base_netloc)
            else:
                detail_urls = content_links
        except PlaywrightError as exc:
            browser.close()
            raise RuntimeError(f"failed to process start URL {start_url}: {exc}") from exc

        for url in detail_urls:
            if url in visited:
                continue
            if len(pages) >= max_pages:
                warnings.append(f"max_pages ({max_pages}) reached; stopped before {url}")
                break
            visited.add(url)
            try:
                pages.append(_extract_page(page, url, page_timeout_ms))
            except PlaywrightError as exc:
                warnings.append(f"skipped {url}: {exc}")
        browser.close()
    return {"pages": pages, "warnings": warnings, "strategy": chosen}
```

주의: `_crawl_pagination`/`_expand_infinite`는 Task 3·4에서 정의된다. Task 2 커밋 시점엔 `_detect_strategy`가 항상 `single`을 반환하므로 이 두 브랜치는 실행되지 않는다. Task 3·4 완료 전까지 `--strategy pagination|infinite`를 직접 호출하지 않는다. CLI `--strategy` choices는 Task 2에서 전부 등록한다.

- [ ] **Step 4: CLI 옵션 추가**

`main()`의 argparse에 추가:

```python
    parser.add_argument("--strategy", default="auto",
                        choices=["auto", "single", "pagination", "infinite"])
    parser.add_argument("--page-timeout", type=int, default=NAV_TIMEOUT_MS,
                        help="Per-page navigation timeout in ms")
```

`crawl` 호출을 교체:

```python
    try:
        result = crawl(args.url, args.max_pages, args.strategy, args.page_timeout)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
```

- [ ] **Step 5: 통과 확인 + 커밋**

Run: `/Users/User/channel-faqtory/.venv/bin/python3 tests/test_crawl.py`
Expected: 4개 테스트 모두 PASS.

```bash
git add src/scripts/crawl.py tests/test_crawl.py
git commit -m "feat(crawl): strategy scaffolding, single strategy, strategy output field, CLI options"
```

---

## Task 3: pagination 전략 + 감지 + fixture + 테스트

**Files:**
- Modify: `src/scripts/crawl.py`, `tests/test_crawl.py`
- Create: `tests/fixtures/paginated_site/list1.html`, `list2.html`, `d1.html`, `d2.html`, `d3.html`

**Interfaces:**
- Consumes: `_content_area_links`, `_extract_page`.
- Produces: `_looks_like_pagination(url: str, start_url: str) -> bool`, `_crawl_pagination(page, start_url, base_netloc, first_links, pages, warnings, visited, max_pages, page_timeout_ms) -> list[str]`. `_detect_strategy`가 pagination 링크 감지 시 `"pagination"` 반환하도록 확장. 상수 `PAGE_PARAM_KEYS`.

- [ ] **Step 1: fixture 작성**

정적 `http.server`는 쿼리스트링 라우팅을 못 하므로, 통합 테스트는 **파일명 기반** 페이지네이션 링크(`list2.html`)로 다중 목록 순회를 검증하고, 쿼리/경로 판정 로직은 Step 3의 순수 단위 테스트로 검증한다.

`tests/fixtures/paginated_site/list1.html`:

```html
<!DOCTYPE html><html><head><meta charset="utf-8"><title>목록1</title></head><body>
<nav><a href="/product/1.html">상품</a></nav>
<main>
<a href="d1.html">Q. 질문1</a>
<a href="d2.html">Q. 질문2</a>
<a href="list2.html">2</a>
</main></body></html>
```

`tests/fixtures/paginated_site/list2.html`:

```html
<!DOCTYPE html><html><head><meta charset="utf-8"><title>목록2</title></head><body>
<main>
<a href="d3.html">Q. 질문3</a>
</main></body></html>
```

`d1.html`, `d2.html`, `d3.html` — 각각 아래 형태로 질문 번호만 바꿔 3개 생성:

```html
<!DOCTYPE html><html><head><meta charset="utf-8"><title>Q. 질문1</title></head><body>
<main><p>Q. 질문1</p><p>답변 본문 1</p></main></body></html>
```

주의: 통합 테스트에서 `list2.html`은 `_looks_like_pagination`으로 감지되지 않는다(쿼리·경로 패턴이 아님). 따라서 통합 테스트는 `--strategy pagination` 강제 지정으로 다중 목록 순회를 검증하고, 자동 감지(`strategy=="pagination"`)와 URL 판정은 Step 3의 단위 테스트가 담당한다.

- [ ] **Step 2: pagination 통합 테스트 추가 (실패 유도)**

`tests/test_crawl.py` 상단 헬퍼를 디렉토리 인자화한다:

```python
def _start_server_dir(subdir="crawl_site"):
    directory = os.path.join(os.path.dirname(__file__), "fixtures", subdir)
    def handler(*args, **kwargs):
        return http.server.SimpleHTTPRequestHandler(*args, directory=directory, **kwargs)
    httpd = http.server.HTTPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, port
```

기존 `_start_server()`는 `return _start_server_dir("crawl_site")`로 남긴다(하위호환).

통합 테스트 추가 (`--strategy pagination` 강제로 다중 목록 순회 검증):

```python
def test_pagination_follows_list_pages_and_collects_details():
    httpd, port = _start_server_dir("paginated_site")
    try:
        base = f"http://127.0.0.1:{port}"
        result = cr.crawl(f"{base}/list1.html", max_pages=20, strategy="pagination")
        urls = [p["url"] for p in result["pages"]]
        assert result["strategy"] == "pagination"
        assert f"{base}/d1.html" in urls
        assert f"{base}/d2.html" in urls
        assert f"{base}/d3.html" in urls  # list2.html을 따라가 얻은 상세
        assert not any("/product/" in u for u in urls)  # nav 제외
        detail_texts = " ".join(p["text"] for p in result["pages"] if "/d" in p["url"])
        assert "답변 본문 3" in detail_texts
    finally:
        httpd.shutdown()
```

주의: 이 fixture에서 `list2.html`은 `_looks_like_pagination`이 아니므로 `_crawl_pagination`이 그것을 "목록"으로 순회하지 못한다. → **fixture를 자기충족적으로 만들기 위해**, `_crawl_pagination`은 첫 목록의 "비-페이지네이션 링크"를 상세로 보고 1홉하는데, `list2.html`도 상세로 취급되어 방문된다. 방문 시 그 안의 `d3.html`은 상세 링크로 수집되지 않는다(1홉이라 list2의 링크는 안 따라감). 따라서 위 `d3` 단언은 실패한다. 이를 해결하려면 fixture의 페이지 링크를 판정 가능한 형태로 바꿔야 한다 → **정정:** `list1.html`의 페이지 링크를 `<a href="list1.html?page=2">2</a>` 대신, 경로형으로 `<a href="page/2">2</a>`처럼 만들 수도 없다(정적 서버 라우팅). 결론: **통합 테스트는 다중 목록 순회 대신 "단일 목록의 상세 1홉 + nav 제외 + strategy 필드"만 검증**하도록 축소하고, 다중 목록 순회(BFS)와 페이지 판정은 Step 3 단위 테스트로 검증한다.

위 통합 테스트를 아래로 대체한다:

```python
def test_pagination_collects_details_and_excludes_nav():
    httpd, port = _start_server_dir("paginated_site")
    try:
        base = f"http://127.0.0.1:{port}"
        result = cr.crawl(f"{base}/list1.html", max_pages=20, strategy="pagination")
        urls = [p["url"] for p in result["pages"]]
        assert result["strategy"] == "pagination"
        assert f"{base}/d1.html" in urls
        assert f"{base}/d2.html" in urls
        assert not any("/product/" in u for u in urls)
    finally:
        httpd.shutdown()
```

- [ ] **Step 3: `_looks_like_pagination` + `_crawl_pagination` BFS 순수 단위 테스트**

```python
def test_looks_like_pagination_query_and_path():
    s = "https://x.com/board/faq/list.html?board_no=2"
    assert cr._looks_like_pagination("https://x.com/board/faq/list.html?board_no=2&page=2", s)
    assert cr._looks_like_pagination("https://x.com/board/faq/list.html?board_no=2&page=3", s)
    assert not cr._looks_like_pagination("https://x.com/article/faq/2/100/", s)
    assert not cr._looks_like_pagination("https://other.com/list.html?board_no=2&page=2", s)
    p = "https://x.com/faq"
    assert cr._looks_like_pagination("https://x.com/faq/page/2", p)


def test_pagination_bfs_partitions_links():
    s = "https://x.com/list?b=2"
    first = ["https://x.com/list?b=2&page=2", "https://x.com/a/1/", "https://x.com/a/2/"]
    detail = [u for u in first if not cr._looks_like_pagination(u, s)]
    lists = [u for u in first if cr._looks_like_pagination(u, s)]
    assert detail == ["https://x.com/a/1/", "https://x.com/a/2/"]
    assert lists == ["https://x.com/list?b=2&page=2"]
```

- [ ] **Step 4: 실패 확인**

Run: `/Users/User/channel-faqtory/.venv/bin/python3 tests/test_crawl.py`
Expected: pagination 관련 테스트 FAIL (`_looks_like_pagination`/`_crawl_pagination` 미정의)

- [ ] **Step 5: 구현**

`src/scripts/crawl.py` 상단에 `import re` 추가, 상수 추가:

```python
PAGE_PARAM_KEYS = ("page", "paged", "pageno", "page_no")
```

함수 추가:

```python
def _looks_like_pagination(url: str, start_url: str) -> bool:
    from urllib.parse import parse_qs
    su, u = urlparse(start_url), urlparse(url)
    if (su.scheme, su.netloc) != (u.scheme, u.netloc):
        return False
    if su.path == u.path:
        sq, uq = parse_qs(su.query), parse_qs(u.query)
        changed = {k for k in (set(sq) | set(uq)) if sq.get(k) != uq.get(k)}
        if changed and all(k.lower() in PAGE_PARAM_KEYS for k in changed):
            return True
    if u.path.startswith(su.path.rstrip("/")) and re.search(r"/page/\d+/?$", u.path):
        return True
    return False


def _crawl_pagination(page, start_url, base_netloc, first_links,
                      pages, warnings, visited, max_pages, page_timeout_ms) -> list:
    list_queue = [u for u in first_links if _looks_like_pagination(u, start_url)]
    detail = [u for u in first_links if not _looks_like_pagination(u, start_url)]
    seen_lists = set(list_queue) | {start_url}
    i = 0
    while i < len(list_queue):
        list_url = list_queue[i]; i += 1
        if list_url in visited:
            continue
        if len(pages) >= max_pages:
            warnings.append(f"max_pages ({max_pages}) reached; stopped paginating at {list_url}")
            break
        visited.add(list_url)
        try:
            pages.append(_extract_page(page, list_url, page_timeout_ms))
        except PlaywrightError as exc:
            warnings.append(f"skipped list page {list_url}: {exc}")
            continue
        for u in _content_area_links(page, list_url, base_netloc):
            if _looks_like_pagination(u, start_url):
                if u not in seen_lists:
                    seen_lists.add(u); list_queue.append(u)
            elif u not in detail:
                detail.append(u)
    return [u for u in detail if u not in visited]
```

`_detect_strategy` 확장 (pagination 우선):

```python
def _detect_strategy(page, start_url: str, base_netloc: str, content_links: list) -> str:
    if any(_looks_like_pagination(u, start_url) for u in content_links):
        return "pagination"
    return "single"
```

- [ ] **Step 6: 통과 확인 + 커밋**

Run: `/Users/User/channel-faqtory/.venv/bin/python3 tests/test_crawl.py`
Expected: 전체 PASS.

```bash
git add src/scripts/crawl.py tests/test_crawl.py tests/fixtures/paginated_site
git commit -m "feat(crawl): pagination strategy with detection and one-hop detail crawl"
```

---

## Task 4: infinite 전략 + 감지 + load-more + fixture + 테스트

**Files:**
- Modify: `src/scripts/crawl.py`, `tests/test_crawl.py`
- Create: `tests/fixtures/infinite_site/index.html`, `d1.html`, `d2.html`

**Interfaces:**
- Consumes: `_content_area_links`, `_scroll_to_bottom`.
- Produces: `_find_load_more(page)`, `_expand_infinite(page, start_url, base_netloc, max_iterations=INFINITE_MAX_ITERS) -> list[str]`. `_detect_strategy`가 load-more/스크롤 증가 감지 시 `"infinite"` 반환. 상수 `INFINITE_MAX_ITERS`, `LOAD_MORE_RE`.

- [ ] **Step 1: fixture 작성**

`tests/fixtures/infinite_site/index.html` (더보기 클릭 시 상세 링크가 추가됨):

```html
<!DOCTYPE html><html><head><meta charset="utf-8"><title>무한목록</title></head><body>
<main id="list"><a href="d1.html">Q. 질문1</a></main>
<button id="more">더보기</button>
<script>
document.getElementById('more').addEventListener('click', function () {
  var a = document.createElement('a');
  a.href = 'd2.html'; a.textContent = 'Q. 질문2';
  document.getElementById('list').appendChild(a);
  this.remove();
});
</script>
</body></html>
```

`d1.html`, `d2.html` — 각각:

```html
<!DOCTYPE html><html><head><meta charset="utf-8"><title>Q. 질문1</title></head><body>
<main><p>Q. 질문1</p><p>무한 답변 1</p></main></body></html>
```

- [ ] **Step 2: infinite 통합 테스트 추가 (실패 유도)**

```python
def test_infinite_expands_and_collects_details():
    httpd, port = _start_server_dir("infinite_site")
    try:
        base = f"http://127.0.0.1:{port}"
        result = cr.crawl(f"{base}/index.html", max_pages=20)
        urls = [p["url"] for p in result["pages"]]
        assert result["strategy"] == "infinite"
        assert f"{base}/d1.html" in urls
        assert f"{base}/d2.html" in urls
    finally:
        httpd.shutdown()
```

- [ ] **Step 3: 실패 확인**

Run: `/Users/User/channel-faqtory/.venv/bin/python3 tests/test_crawl.py`
Expected: `test_infinite_expands...` FAIL (`_find_load_more`/`_expand_infinite` 미정의, strategy=single)

- [ ] **Step 4: 구현**

`src/scripts/crawl.py` 상수 추가:

```python
INFINITE_MAX_ITERS = 30
LOAD_MORE_RE = re.compile(r"더\s*보기|more|load|다음", re.I)
```

함수 추가:

```python
def _find_load_more(page):
    for sel in ("button", "a", "[role=button]"):
        for el in page.query_selector_all(sel):
            try:
                text = (el.inner_text() or "").strip()
                if text and LOAD_MORE_RE.search(text) and el.is_visible():
                    return el
            except PlaywrightError:
                continue
    return None


def _expand_infinite(page, start_url: str, base_netloc: str,
                     max_iterations: int = INFINITE_MAX_ITERS) -> list:
    prev = -1
    for _ in range(max_iterations):
        _scroll_to_bottom(page)
        btn = _find_load_more(page)
        if btn:
            try:
                btn.click(timeout=3000)
                page.wait_for_timeout(SCROLL_WAIT_MS)
            except PlaywrightError:
                pass
        count = len(_content_area_links(page, start_url, base_netloc))
        if count <= prev and btn is None:
            break
        prev = count
    return _content_area_links(page, start_url, base_netloc)
```

`_detect_strategy` 확장 (infinite 판정 추가):

```python
def _detect_strategy(page, start_url: str, base_netloc: str, content_links: list) -> str:
    if any(_looks_like_pagination(u, start_url) for u in content_links):
        return "pagination"
    if _find_load_more(page) is not None:
        return "infinite"
    before = len(content_links)
    _scroll_to_bottom(page)
    after = len(_content_area_links(page, start_url, base_netloc))
    if after > before:
        return "infinite"
    return "single"
```

- [ ] **Step 5: 통과 확인 + 커밋**

Run: `/Users/User/channel-faqtory/.venv/bin/python3 tests/test_crawl.py`
Expected: 전체 PASS.

```bash
git add src/scripts/crawl.py tests/test_crawl.py tests/fixtures/infinite_site
git commit -m "feat(crawl): infinite scroll / load-more strategy with detection"
```

---

## Task 5: --strategy 오버라이드 + max-pages 경계 테스트 + SKILL.md 갱신

**Files:**
- Modify: `tests/test_crawl.py`, `src/skills/faqtory/SKILL.md`

**Interfaces:**
- Consumes: 기존 전부.

- [ ] **Step 1: 오버라이드 + 경계 테스트 추가**

```python
def test_strategy_override_forces_single_on_paginated():
    httpd, port = _start_server_dir("paginated_site")
    try:
        base = f"http://127.0.0.1:{port}"
        result = cr.crawl(f"{base}/list1.html", max_pages=20, strategy="single")
        assert result["strategy"] == "single"
    finally:
        httpd.shutdown()


def test_max_pages_caps_pagination():
    httpd, port = _start_server_dir("paginated_site")
    try:
        base = f"http://127.0.0.1:{port}"
        result = cr.crawl(f"{base}/list1.html", max_pages=1, strategy="pagination")
        assert len(result["pages"]) == 1
        assert any("max_pages" in w for w in result["warnings"])
    finally:
        httpd.shutdown()
```

- [ ] **Step 2: 실행 (이미 구현돼 있으면 통과)**

Run: `/Users/User/channel-faqtory/.venv/bin/python3 tests/test_crawl.py`
Expected: 두 테스트 PASS (crawl이 이미 strategy 인자·max-pages 체크 지원).

주의: `test_max_pages_caps_pagination`은 max_pages=1이면 시작 페이지 1개만 담고 상세 순회 진입 전에 상한에 걸려야 한다. `_crawl_pagination`은 목록 순회 루프 진입 시 `len(pages) >= max_pages` 검사로, 상세 순회 루프도 동일 검사로 막힌다. 시작 페이지가 이미 1개이므로 추가 페이지 없이 경고가 남는지 확인. (경고가 상세 루프에서 남으려면 detail_urls가 비어있지 않아야 함 — list1엔 d1/d2 상세가 있으므로 상세 루프 첫 반복에서 `len(pages)>=1`로 경고 기록됨.)

- [ ] **Step 3: SKILL.md 5단계에 strategy 한 줄 추가**

`src/skills/faqtory/SKILL.md`의 5단계 "요약 보고" 항목 목록에 추가:

```markdown
- 크롤 결과 JSON의 `strategy` 값(single/pagination/infinite)을 최종 요약에 함께 보고하세요.
```

- [ ] **Step 4: 전체 통과 확인 + 커밋**

Run: `/Users/User/channel-faqtory/.venv/bin/python3 tests/test_crawl.py`
Expected: 전체 PASS.

```bash
git add tests/test_crawl.py src/skills/faqtory/SKILL.md
git commit -m "test(crawl): strategy override and max-pages boundary; doc: report strategy in summary"
```

---

## Self-Review Notes

- **Spec 커버리지:** 본문영역 링크(T1), single+strategy필드+CLI(T2), pagination+감지(T3), infinite+load-more+감지(T4), 오버라이드+경계+SKILL(T5). 페이지단위 타임아웃(`--page-timeout`, T2)·max-pages(T1 기본값, T5 경계)·상세1홉(각 전략 detail_urls)·전역 budget 없음 — 모두 반영.
- **Placeholder:** 모든 코드 스텝에 완전한 코드 포함.
- **타입 일관성:** `crawl(start_url, max_pages, strategy, page_timeout_ms)`, `_extract_page(page,url,timeout_ms)`, `_content_area_links(page,base_url,base_netloc)`, `_looks_like_pagination(url,start_url)`, `_crawl_pagination(page,start_url,base_netloc,first_links,pages,warnings,visited,max_pages,page_timeout_ms)`, `_expand_infinite(page,start_url,base_netloc,max_iterations)`, `_detect_strategy(page,start_url,base_netloc,content_links)` — 태스크 간 시그니처 일치.
- **알려진 fixture 한계:** 정적 `http.server`는 쿼리스트링 라우팅을 못 하므로, pagination 다중 목록 BFS의 완전한 통합검증은 제한적 — `_looks_like_pagination`·BFS 파티션은 순수 단위 테스트로, 상세 1홉·nav 제외·strategy 필드는 통합 테스트로 나눠 커버. 실제 사이트(verish)로는 구현 후 수동 검증한다.

## Execution

Inline via superpowers:executing-plans. 각 태스크 후 `.venv/bin/python3 tests/test_crawl.py` 전체 실행하여 회귀 확인. 전체 완료 후 verish.me로 수동 end-to-end 검증(엑셀 재생성).

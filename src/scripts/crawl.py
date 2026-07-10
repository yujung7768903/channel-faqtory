#!/usr/bin/env python3
"""시작 URL을 순회 전략(단일/페이지네이션/무한스크롤)에 따라 크롤링한다.

같은 도메인, 본문 영역(content-area) 링크만 대상으로 하며, 상세 페이지까지는
1홉만 따라간다. 스크롤로 로드되는 콘텐츠도 인식한다. 페이지 조회는 Playwright의
비동기 API를 통해 (--concurrency로 제한된) 동시 실행으로 이뤄진다: 페이지네이션
탐색은 병렬 BFS "프론티어" 방식으로 진행되고(각 라운드의 목록 페이지들을 함께
조회한 뒤, 새로 발견된 목록/상세 링크가 다음 라운드를 구성한다), 상세 페이지는
항상 한 번의 병렬 배치로 조회한다. 무한스크롤 확장은 순차적으로 처리한다(하나의
상태를 가진 페이지에서 "더 보기"를 반복 클릭해야 하기 때문). 다만 그렇게 발견된
상세 페이지들은 다른 전략과 마찬가지로 병렬로 조회한다.

시작 URL 자체가 FAQ/Q&A로 보이지 않으면(제목·본문에 FAQ 신호가 없으면), 먼저
nav를 포함한 페이지 전체에서 "FAQ"/"자주 묻는 질문" 문구의 메뉴 링크를 찾아 그
페이지로 옮겨간 뒤 순회한다. 그런 링크조차 없으면 크롤링을 진행하지 않고
RuntimeError로 실패를 보고한다(홈페이지 전체를 오검색하지 않기 위함).

실행: python3 src/scripts/crawl.py <url> [--max-pages N] [--concurrency N]
     [--strategy auto|single|pagination|infinite] [--page-timeout MS] [--output PATH]
"""
import argparse
import asyncio
import re
import sys
from urllib.parse import parse_qs, urljoin, urlparse

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import async_playwright

from _cli_common import run_and_report

DEFAULT_MAX_PAGES = 200
DEFAULT_CONCURRENCY = 4
SCROLL_MAX_ITERATIONS = 20
SCROLL_WAIT_MS = 300
NAV_TIMEOUT_MS = 15000
INFINITE_MAX_ITERS = 30
PAGE_PARAM_KEYS = ("page", "paged", "pageno", "page_no")
LOAD_MORE_RE = re.compile(r"더\s*보기|more|load|다음", re.I)
FAQ_LABEL_RE = re.compile(r"faq|자주\s*묻는\s*질문|자주\s*하는\s*질문", re.I)
FAQ_QA_MARK_RE = re.compile(r"\bQ[.:]")
NO_FAQ_PAGE_MESSAGE = (
    "FAQ 작성에 적합한 페이지를 찾지 못했습니다. FAQ 전용 페이지가 있는지 확인해 주세요."
)


def _same_domain(url: str, base_netloc: str) -> bool:
    """url의 호스트가 시작 URL과 같은 도메인인지 확인한다."""
    return urlparse(url).netloc == base_netloc


def _normalize_links(hrefs: list, base_url: str, base_netloc: str) -> list:
    """href 목록을 절대 URL로 변환하고, 중복/앵커/자기참조/타 도메인 링크를 제거한다."""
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


async def _content_area_links(page, base_url: str, base_netloc: str) -> list:
    """nav/header/footer/aside 영역을 제외한 본문 영역의 링크만 수집한다."""
    hrefs = await page.eval_on_selector_all(
        "a[href]",
        "els => els.filter(e => !e.closest('nav,header,footer,aside'))"
        ".map(e => e.getAttribute('href'))",
    )
    return _normalize_links(hrefs, base_url, base_netloc)


async def _content_area_text(page) -> str:
    """nav/header/footer/aside를 제외한 본문 영역의 텍스트만 반환한다.

    (홈페이지 nav에 "자주 묻는 질문" 메뉴가 있으면 그 문구가 본문 판단을
    오염시키므로, 메뉴 링크 탐색과 같은 방식으로 본문 영역만 따로 본다.)
    """
    return await page.evaluate(
        "() => { const c = document.body.cloneNode(true);"
        "c.querySelectorAll('nav,header,footer,aside').forEach(el => el.remove());"
        "return c.textContent || ''; }"
    )


def _looks_like_faq_page(title: str, content_text: str) -> bool:
    """시작 페이지의 본문 영역 자체가 이미 FAQ/Q&A로 보이는지 제목·본문 신호로 판단한다."""
    return bool(
        FAQ_LABEL_RE.search(title)
        or FAQ_LABEL_RE.search(content_text)
        or FAQ_QA_MARK_RE.search(content_text)
    )


async def _find_faq_link(page, base_url: str, base_netloc: str):
    """nav/header를 포함한 페이지 전체 링크 중 'FAQ'/'자주 묻는 질문' 문구를 가진
    첫 링크의 절대 URL을 반환한다. 없으면 None."""
    pairs = await page.eval_on_selector_all(
        "a[href]",
        "els => els.map(e => [e.getAttribute('href'), (e.innerText || e.textContent || '').trim()])",
    )
    for href, label in pairs:
        if href and FAQ_LABEL_RE.search(label):
            absolute = urljoin(base_url, href).split("#")[0]
            if _same_domain(absolute, base_netloc):
                return absolute
    return None


async def _scroll_to_bottom(page) -> None:
    """더 이상 스크롤 높이가 늘어나지 않을 때까지(또는 최대 횟수까지) 페이지 하단으로 스크롤한다."""
    last_height = await page.evaluate("document.body.scrollHeight")
    for _ in range(SCROLL_MAX_ITERATIONS):
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        await page.wait_for_timeout(SCROLL_WAIT_MS)
        new_height = await page.evaluate("document.body.scrollHeight")
        if new_height == last_height:
            break
        last_height = new_height


# ponytail: FAQ 답변은 보통 클릭 전까지 네이티브 <details>나 CSS로 접힌
# 아코디언 뒤에 숨어 있어서, 렌더링된 가시성을 따라가는 inner_text()로는
# 질문만 보인다. 사이트마다 다른 아코디언 클래스명을 추측하는 대신, 읽기 전에
# 모든 요소를 강제로 펼치고 보이게 만든다.
# 한계: 화면 밖으로 숨기는 "sr-only" 트릭(clip-path, position:-9999px)은
# 이 방식으로 잡히지 않는다; 재발하면 다시 다뤄야 한다.
_REVEAL_HIDDEN_JS = """
() => {
  document.querySelectorAll('details').forEach(d => { d.open = true; });
  const style = document.createElement('style');
  style.textContent = `*, *::before, *::after {
    display: revert !important;
    visibility: visible !important;
    opacity: 1 !important;
    max-height: none !important;
    height: auto !important;
    overflow: visible !important;
  }`;
  document.head.appendChild(style);
}
"""


async def _reveal_hidden_content(page) -> None:
    """숨겨진 아코디언/details 요소를 강제로 펼친다. 실패해도 크롤링 자체는 계속 진행한다."""
    try:
        await page.evaluate(_REVEAL_HIDDEN_JS)
    except PlaywrightError:
        pass


async def _extract_page(page, url: str, timeout_ms: int = NAV_TIMEOUT_MS) -> dict:
    """페이지를 열고, 끝까지 스크롤하고, 숨겨진 콘텐츠를 펼친 뒤 제목/본문 텍스트를 추출한다."""
    await page.goto(url, timeout=timeout_ms, wait_until="domcontentloaded")
    await _scroll_to_bottom(page)
    await _reveal_hidden_content(page)
    return {"url": url, "title": await page.title(), "text": await page.inner_text("body")}


def _looks_like_pagination(url: str, start_url: str) -> bool:
    """url이 시작 URL의 페이지네이션(목록) 링크로 보이는지 판단한다.

    같은 경로에서 page/paged 등 페이지 번호 파라미터만 바뀌었거나, 경로 끝이
    /page/숫자 형태이면 페이지네이션 링크로 간주한다.
    """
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


async def _find_load_more(page):
    """"더 보기"류 문구를 담은, 보이는 상태의 버튼/링크 요소를 찾는다. 없으면 None."""
    for sel in ("button", "a", "[role=button]"):
        for el in await page.query_selector_all(sel):
            try:
                text = (await el.inner_text() or "").strip()
                if text and LOAD_MORE_RE.search(text) and await el.is_visible():
                    return el
            except PlaywrightError:
                continue
    return None


async def _expand_infinite(page, start_url: str, base_netloc: str,
                            max_iterations: int = INFINITE_MAX_ITERS) -> list:
    """무한스크롤 페이지를 반복 스크롤/"더 보기" 클릭으로 끝까지 펼친 뒤, 발견된 링크를 모두 반환한다."""
    # ponytail: 본질적으로 순차 처리다 — 각 라운드가 이 한 페이지의 클릭/스크롤
    # 상태에 의존하기 때문. 여기서 발견된 상세 페이지들만 병렬로 처리된다.
    prev = -1
    for _ in range(max_iterations):
        await _scroll_to_bottom(page)
        btn = await _find_load_more(page)
        if btn:
            try:
                await btn.click(timeout=3000)
                await page.wait_for_timeout(SCROLL_WAIT_MS)
            except PlaywrightError:
                pass
        count = len(await _content_area_links(page, start_url, base_netloc))
        if count <= prev and btn is None:
            break
        prev = count
    return await _content_area_links(page, start_url, base_netloc)


async def _visit(context, url: str, base_netloc: str, timeout_ms: int, semaphore):
    """페이지를 조회하고 그 안의 본문 영역 링크도 함께 반환한다(BFS 프론티어용)."""
    async with semaphore:
        page = await context.new_page()
        try:
            data = await _extract_page(page, url, timeout_ms)
            links = await _content_area_links(page, url, base_netloc)
        finally:
            await page.close()
    return data, links


async def _visit_leaf(context, url: str, timeout_ms: int, semaphore):
    """링크를 따라가지 않고 페이지만 조회한다(상세/리프 페이지용)."""
    async with semaphore:
        page = await context.new_page()
        try:
            return await _extract_page(page, url, timeout_ms)
        finally:
            await page.close()


async def _gather_checked(coros):
    """PlaywrightError는 항목별 결과로 담아서 반환하고, 그 외 예외는 그대로 재발생시키는 asyncio.gather."""
    return await asyncio.gather(*coros, return_exceptions=True)


async def _crawl_pagination(context, start_url: str, base_netloc: str, first_links: list,
                             pages: list, warnings: list, visited: set,
                             max_pages: int, page_timeout_ms: int, semaphore) -> list:
    """병렬 BFS: 매 라운드마다 현재 프론티어의 목록 페이지를 모두 동시에 조회한 뒤,
    새로 발견된 목록 링크로 다음 라운드를 구성한다."""
    frontier = [u for u in first_links if _looks_like_pagination(u, start_url)]
    detail = [u for u in first_links if not _looks_like_pagination(u, start_url)]
    seen_lists = set(frontier) | {start_url}
    seen_detail = set(detail)

    while frontier:
        batch = [u for u in frontier if u not in visited]
        if not batch:
            break
        remaining = max_pages - len(pages)
        if remaining <= 0:
            warnings.append(f"max_pages ({max_pages}) reached; stopped paginating at {batch[0]}")
            break
        if len(batch) > remaining:
            warnings.append(
                f"max_pages ({max_pages}) reached; stopped paginating at {batch[remaining]}")
            batch = batch[:remaining]
        visited.update(batch)

        results = await _gather_checked(
            [_visit(context, u, base_netloc, page_timeout_ms, semaphore) for u in batch])

        next_frontier = []
        for url, res in zip(batch, results):
            if isinstance(res, PlaywrightError):
                warnings.append(f"skipped list page {url}: {res}")
                continue
            if isinstance(res, BaseException):
                raise res
            data, links = res
            pages.append(data)
            for u in links:
                if _looks_like_pagination(u, start_url):
                    if u not in seen_lists:
                        seen_lists.add(u)
                        next_frontier.append(u)
                elif u not in seen_detail:
                    seen_detail.add(u)
                    detail.append(u)
        frontier = next_frontier

    return [u for u in detail if u not in visited]


async def _fetch_details(context, urls: list, visited: set, pages: list, warnings: list,
                          max_pages: int, page_timeout_ms: int, semaphore) -> None:
    """max_pages 한도를 지키면서 상세/리프 URL을 한 번의 병렬 배치로 조회한다."""
    todo = [u for u in urls if u not in visited]
    if not todo:
        return
    remaining = max(max_pages - len(pages), 0)
    if len(todo) > remaining:
        stop_at = todo[remaining] if remaining < len(todo) else todo[-1]
        warnings.append(f"max_pages ({max_pages}) reached; stopped before {stop_at}")
        todo = todo[:remaining]
    if not todo:
        return
    visited.update(todo)

    results = await _gather_checked(
        [_visit_leaf(context, u, page_timeout_ms, semaphore) for u in todo])

    for url, res in zip(todo, results):
        if isinstance(res, PlaywrightError):
            warnings.append(f"skipped {url}: {res}")
            continue
        if isinstance(res, BaseException):
            raise res
        pages.append(res)


async def _detect_strategy(page, start_url: str, base_netloc: str, content_links: list) -> str:
    """페이지네이션 링크, "더 보기" 버튼, 스크롤 시 링크 증가 여부 순으로 확인해
    strategy="auto"일 때 사용할 순회 전략을 자동 판별한다."""
    if any(_looks_like_pagination(u, start_url) for u in content_links):
        return "pagination"
    if await _find_load_more(page) is not None:
        return "infinite"
    before = len(content_links)
    await _scroll_to_bottom(page)
    after = len(await _content_area_links(page, start_url, base_netloc))
    if after > before:
        return "infinite"
    return "single"


async def _crawl_async(start_url: str, max_pages: int, strategy: str,
                        page_timeout_ms: int, concurrency: int) -> dict:
    """실제 크롤링 본체: 브라우저를 띄우고 시작 페이지를 조회한 뒤,
    선택된 전략(pagination/infinite/single)에 맞게 상세 페이지들을 마저 조회한다."""
    base_netloc = urlparse(start_url).netloc
    pages, warnings = [], []
    visited = {start_url}
    semaphore = asyncio.Semaphore(max(concurrency, 1))

    async with async_playwright() as p:
        browser = await p.chromium.launch()
        context = await browser.new_context()
        page = await context.new_page()
        try:
            pages.append(await _extract_page(page, start_url, page_timeout_ms))
        except PlaywrightError as exc:
            await browser.close()
            raise RuntimeError(f"failed to load start URL {start_url}: {exc}") from exc

        faq_redirect_url = None
        start_page = pages[0]
        if not _looks_like_faq_page(start_page["title"], await _content_area_text(page)):
            faq_url = await _find_faq_link(page, start_url, base_netloc)
            if faq_url is None:
                await browser.close()
                raise RuntimeError(NO_FAQ_PAGE_MESSAGE)
            if faq_url != start_url:
                faq_redirect_url = faq_url
                start_url = faq_url
                visited = {start_url}
                try:
                    pages[0] = await _extract_page(page, start_url, page_timeout_ms)
                except PlaywrightError as exc:
                    await browser.close()
                    raise RuntimeError(f"failed to load start URL {start_url}: {exc}") from exc

        try:
            content_links = await _content_area_links(page, start_url, base_netloc)
            chosen = strategy if strategy != "auto" else await _detect_strategy(
                page, start_url, base_netloc, content_links)
            if chosen == "pagination":
                detail_urls = await _crawl_pagination(
                    context, start_url, base_netloc, content_links,
                    pages, warnings, visited, max_pages, page_timeout_ms, semaphore)
            elif chosen == "infinite":
                detail_urls = await _expand_infinite(page, start_url, base_netloc)
            else:
                detail_urls = content_links
        except PlaywrightError as exc:
            await browser.close()
            raise RuntimeError(f"failed to process start URL {start_url}: {exc}") from exc

        await _fetch_details(context, detail_urls, visited, pages, warnings,
                              max_pages, page_timeout_ms, semaphore)
        await browser.close()

    return {
        "pages": pages,
        "warnings": warnings,
        "strategy": chosen,
        "faq_redirect_url": faq_redirect_url,
    }


def crawl(start_url: str, max_pages: int = DEFAULT_MAX_PAGES,
          strategy: str = "auto", page_timeout_ms: int = NAV_TIMEOUT_MS,
          concurrency: int = DEFAULT_CONCURRENCY) -> dict:
    """비동기 크롤링을 동기 함수로 감싼 공개 진입점."""
    return asyncio.run(_crawl_async(start_url, max_pages, strategy, page_timeout_ms, concurrency))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Crawl an FAQ URL (same domain, scroll-aware, traversal strategies)."
    )
    parser.add_argument("url")
    parser.add_argument("--max-pages", type=int, default=DEFAULT_MAX_PAGES)
    parser.add_argument("--strategy", default="auto",
                        choices=["auto", "single", "pagination", "infinite"])
    parser.add_argument("--page-timeout", type=int, default=NAV_TIMEOUT_MS,
                        help="Per-page navigation timeout in ms")
    parser.add_argument("--concurrency", type=int, default=DEFAULT_CONCURRENCY,
                        help="Max pages fetched at once (be polite to small sites)")
    parser.add_argument("--output", default=None, help="Write JSON here instead of stdout")
    args = parser.parse_args()

    return run_and_report(
        lambda: crawl(args.url, args.max_pages, args.strategy, args.page_timeout,
                      args.concurrency),
        args.output,
    )


if __name__ == "__main__":
    sys.exit(main())

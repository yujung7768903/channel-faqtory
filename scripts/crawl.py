#!/usr/bin/env python3
"""Crawl a start URL with traversal strategies (single / pagination / infinite).

Same-domain, content-area links only, one-hop to detail pages, scroll-aware.
Page fetches run concurrently (bounded by --concurrency) via Playwright's
async API: pagination discovery runs as parallel BFS "frontiers" (each
round's list pages are fetched together, then the newly-discovered list/detail
links form the next round), and detail pages are always fetched as one
parallel batch. Infinite-scroll expansion stays sequential (it depends on
repeatedly clicking "load more" on one stateful page), but the detail pages
it discovers are then fetched in parallel like any other strategy.

Run: python3 scripts/crawl.py <url> [--max-pages N] [--concurrency N]
     [--strategy auto|single|pagination|infinite] [--page-timeout MS] [--output PATH]
"""
import argparse
import asyncio
import json
import re
import sys
from urllib.parse import parse_qs, urljoin, urlparse

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import async_playwright

DEFAULT_MAX_PAGES = 200
DEFAULT_CONCURRENCY = 4
SCROLL_MAX_ITERATIONS = 20
SCROLL_WAIT_MS = 300
NAV_TIMEOUT_MS = 15000
INFINITE_MAX_ITERS = 30
PAGE_PARAM_KEYS = ("page", "paged", "pageno", "page_no")
LOAD_MORE_RE = re.compile(r"더\s*보기|more|load|다음", re.I)


def _same_domain(url: str, base_netloc: str) -> bool:
    return urlparse(url).netloc == base_netloc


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


async def _content_area_links(page, base_url: str, base_netloc: str) -> list:
    hrefs = await page.eval_on_selector_all(
        "a[href]",
        "els => els.filter(e => !e.closest('nav,header,footer,aside'))"
        ".map(e => e.getAttribute('href'))",
    )
    return _normalize_links(hrefs, base_url, base_netloc)


async def _scroll_to_bottom(page) -> None:
    last_height = await page.evaluate("document.body.scrollHeight")
    for _ in range(SCROLL_MAX_ITERATIONS):
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        await page.wait_for_timeout(SCROLL_WAIT_MS)
        new_height = await page.evaluate("document.body.scrollHeight")
        if new_height == last_height:
            break
        last_height = new_height


# ponytail: FAQ answers are commonly hidden behind native <details> or a
# CSS-collapsed accordion until clicked, so inner_text() (which follows
# rendered visibility) only sees the questions. Force everything open/visible
# before reading instead of guessing per-site accordion class names.
# Ceiling: off-screen "sr-only" tricks (clip-path, position:-9999px) aren't
# caught by this; revisit if that recurs.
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
    try:
        await page.evaluate(_REVEAL_HIDDEN_JS)
    except PlaywrightError:
        pass


async def _extract_page(page, url: str, timeout_ms: int = NAV_TIMEOUT_MS) -> dict:
    await page.goto(url, timeout=timeout_ms, wait_until="domcontentloaded")
    await _scroll_to_bottom(page)
    await _reveal_hidden_content(page)
    return {"url": url, "title": await page.title(), "text": await page.inner_text("body")}


def _looks_like_pagination(url: str, start_url: str) -> bool:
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
    # ponytail: inherently sequential — each round depends on the click/scroll
    # state of this one page. Only the detail pages it surfaces get parallelized.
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
    """Fetch a page and its outbound content-area links (used for BFS frontiers)."""
    async with semaphore:
        page = await context.new_page()
        try:
            data = await _extract_page(page, url, timeout_ms)
            links = await _content_area_links(page, url, base_netloc)
        finally:
            await page.close()
    return data, links


async def _visit_leaf(context, url: str, timeout_ms: int, semaphore):
    """Fetch a page without following its links (detail/leaf pages)."""
    async with semaphore:
        page = await context.new_page()
        try:
            return await _extract_page(page, url, timeout_ms)
        finally:
            await page.close()


async def _gather_checked(coros):
    """asyncio.gather that reports PlaywrightError per-item but re-raises anything else."""
    return await asyncio.gather(*coros, return_exceptions=True)


async def _crawl_pagination(context, start_url: str, base_netloc: str, first_links: list,
                             pages: list, warnings: list, visited: set,
                             max_pages: int, page_timeout_ms: int, semaphore) -> list:
    """Parallel BFS: each round fetches every list page in the current frontier
    concurrently, then expands to the next round from newly-discovered list links."""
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
    """Fetch every detail/leaf URL as one parallel batch, respecting max_pages."""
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

    return {"pages": pages, "warnings": warnings, "strategy": chosen}


def crawl(start_url: str, max_pages: int = DEFAULT_MAX_PAGES,
          strategy: str = "auto", page_timeout_ms: int = NAV_TIMEOUT_MS,
          concurrency: int = DEFAULT_CONCURRENCY) -> dict:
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

    try:
        result = crawl(args.url, args.max_pages, args.strategy, args.page_timeout,
                        args.concurrency)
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

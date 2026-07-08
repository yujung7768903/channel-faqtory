#!/usr/bin/env python3
"""Crawl a start URL with traversal strategies (single / pagination / infinite).

Same-domain, content-area links only, one-hop to detail pages, scroll-aware.

Run: python3 scripts/crawl.py <url> [--max-pages N]
     [--strategy auto|single|pagination|infinite] [--page-timeout MS] [--output PATH]
"""
import argparse
import json
import re
import sys
from urllib.parse import parse_qs, urljoin, urlparse

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

DEFAULT_MAX_PAGES = 200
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


def _content_area_links(page, base_url: str, base_netloc: str) -> list:
    hrefs = page.eval_on_selector_all(
        "a[href]",
        "els => els.filter(e => !e.closest('nav,header,footer,aside'))"
        ".map(e => e.getAttribute('href'))",
    )
    return _normalize_links(hrefs, base_url, base_netloc)


def _scroll_to_bottom(page) -> None:
    last_height = page.evaluate("document.body.scrollHeight")
    for _ in range(SCROLL_MAX_ITERATIONS):
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(SCROLL_WAIT_MS)
        new_height = page.evaluate("document.body.scrollHeight")
        if new_height == last_height:
            break
        last_height = new_height


def _extract_page(page, url: str, timeout_ms: int = NAV_TIMEOUT_MS) -> dict:
    page.goto(url, timeout=timeout_ms, wait_until="domcontentloaded")
    _scroll_to_bottom(page)
    return {"url": url, "title": page.title(), "text": page.inner_text("body")}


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


def _crawl_pagination(page, start_url, base_netloc, first_links,
                      pages, warnings, visited, max_pages, page_timeout_ms) -> list:
    list_queue = [u for u in first_links if _looks_like_pagination(u, start_url)]
    detail = [u for u in first_links if not _looks_like_pagination(u, start_url)]
    seen_lists = set(list_queue) | {start_url}
    i = 0
    while i < len(list_queue):
        list_url = list_queue[i]
        i += 1
        if list_url in visited:
            continue
        if len(pages) >= max_pages:
            warnings.append(
                f"max_pages ({max_pages}) reached; stopped paginating at {list_url}")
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
                    seen_lists.add(u)
                    list_queue.append(u)
            elif u not in detail:
                detail.append(u)
    return [u for u in detail if u not in visited]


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
    parser.add_argument("--output", default=None, help="Write JSON here instead of stdout")
    args = parser.parse_args()

    try:
        result = crawl(args.url, args.max_pages, args.strategy, args.page_timeout)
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

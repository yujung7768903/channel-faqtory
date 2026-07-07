#!/usr/bin/env python3
"""Crawl a start URL (same domain, depth 1) with scroll-triggered lazy-load capture.

Run: python3 scripts/crawl.py <url> [--max-pages N] [--output PATH]
"""
import argparse
import json
import sys
from urllib.parse import urljoin, urlparse

from playwright.sync_api import Error as PlaywrightError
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
        except PlaywrightError as exc:
            browser.close()
            raise RuntimeError(f"failed to load start URL {start_url}: {exc}") from exc
        pages.append(first)

        try:
            links = _collect_links(page, start_url, base_netloc)
        except PlaywrightError as exc:
            browser.close()
            raise RuntimeError(f"failed to collect links from {start_url}: {exc}") from exc

        for link in links:
            if len(pages) >= max_pages:
                warnings.append(f"max_pages ({max_pages}) reached; stopped before {link}")
                break
            try:
                pages.append(_extract_page(page, link))
            except PlaywrightError as exc:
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

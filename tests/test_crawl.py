"""Assert-based self-check for scripts/crawl.py.
Requires: python3 -m playwright install chromium
Run: python3 tests/test_crawl.py
"""
import http.server
import os
import sys
import threading

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import crawl as cr


def _start_server_dir(subdir="crawl_site"):
    directory = os.path.join(os.path.dirname(__file__), "fixtures", subdir)

    def handler(*args, **kwargs):
        return http.server.SimpleHTTPRequestHandler(*args, directory=directory, **kwargs)

    httpd = http.server.HTTPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, port


def _start_server():
    return _start_server_dir("crawl_site")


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


def test_single_strategy_reports_strategy_field():
    httpd, port = _start_server()
    try:
        base = f"http://127.0.0.1:{port}"
        result = cr.crawl(f"{base}/index.html", max_pages=10)
        assert result["strategy"] == "single"
        assert f"{base}/sub.html" in [p["url"] for p in result["pages"]]
    finally:
        httpd.shutdown()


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
        detail_texts = " ".join(p["text"] for p in result["pages"] if "/d" in p["url"])
        assert "답변 본문 1" in detail_texts
    finally:
        httpd.shutdown()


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


def test_strategy_override_forces_single_on_paginated():
    httpd, port = _start_server_dir("paginated_site")
    try:
        base = f"http://127.0.0.1:{port}"
        result = cr.crawl(f"{base}/list1.html", max_pages=20, strategy="single")
        assert result["strategy"] == "single"
    finally:
        httpd.shutdown()


def test_reveals_hidden_accordion_and_details_content():
    httpd, port = _start_server_dir("hidden_faq_site")
    try:
        base = f"http://127.0.0.1:{port}"
        result = cr.crawl(f"{base}/index.html", max_pages=10)
        text = result["pages"][0]["text"]
        assert "네이티브 details 답변" in text
        assert "CSS 숨김 답변" in text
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


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print(f"\n{len(tests)} tests passed.")

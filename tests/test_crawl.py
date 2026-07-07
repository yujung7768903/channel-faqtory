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

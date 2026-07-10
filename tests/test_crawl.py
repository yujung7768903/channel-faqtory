"""src/scripts/crawl.py에 대한 assert 기반 자체 점검 테스트.
필요: python3 -m playwright install chromium
실행: python3 tests/test_crawl.py
"""
import http.server
import os
import sys
import threading

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "scripts"))
import crawl as cr


def _start_server_dir(subdir="crawl_site"):
    """tests/fixtures/<subdir>를 루트로 로컬 HTTP 서버를 띄우고 (httpd, 포트)를 반환한다."""
    directory = os.path.join(os.path.dirname(__file__), "fixtures", subdir)

    def handler(*args, **kwargs):
        return http.server.SimpleHTTPRequestHandler(*args, directory=directory, **kwargs)

    httpd = http.server.HTTPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, port


def _start_server():
    """기본 fixture인 crawl_site로 서버를 띄운다."""
    return _start_server_dir("crawl_site")


def test_crawl_follows_depth1_same_domain_and_captures_scroll_content():
    # 같은 도메인의 1홉 링크만 따라가고, 타 도메인(example.com) 링크는 제외되며,
    # 스크롤로 지연 로딩되는 콘텐츠도 인식하는지 확인한다.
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
    # max_pages 한도에 도달하면 크롤링을 멈추고 경고를 남기는지 확인한다.
    httpd, port = _start_server()
    try:
        result = cr.crawl(f"http://127.0.0.1:{port}/index.html", max_pages=1)
        assert len(result["pages"]) == 1
        assert any("max_pages" in w for w in result["warnings"])
    finally:
        httpd.shutdown()


def test_excludes_nav_links():
    # nav/header/footer/aside 영역의 링크(예: "noise")는 본문 링크 추출에서 제외되는지 확인한다.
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
    # 페이지네이션/무한스크롤 신호가 없는 사이트는 strategy="single"로 판별되는지 확인한다.
    httpd, port = _start_server()
    try:
        base = f"http://127.0.0.1:{port}"
        result = cr.crawl(f"{base}/index.html", max_pages=10)
        assert result["strategy"] == "single"
        assert f"{base}/sub.html" in [p["url"] for p in result["pages"]]
    finally:
        httpd.shutdown()


def test_looks_like_pagination_query_and_path():
    # 쿼리 파라미터(page=N)나 경로(/page/N) 변화로 페이지네이션 링크를 판별하는지 확인한다.
    s = "https://x.com/board/faq/list.html?board_no=2"
    assert cr._looks_like_pagination("https://x.com/board/faq/list.html?board_no=2&page=2", s)
    assert cr._looks_like_pagination("https://x.com/board/faq/list.html?board_no=2&page=3", s)
    assert not cr._looks_like_pagination("https://x.com/article/faq/2/100/", s)
    assert not cr._looks_like_pagination("https://other.com/list.html?board_no=2&page=2", s)
    p = "https://x.com/faq"
    assert cr._looks_like_pagination("https://x.com/faq/page/2", p)


def test_pagination_bfs_partitions_links():
    # 첫 라운드에서 발견된 링크가 목록(페이지네이션)과 상세 링크로 올바르게 나뉘는지 확인한다.
    s = "https://x.com/list?b=2"
    first = ["https://x.com/list?b=2&page=2", "https://x.com/a/1/", "https://x.com/a/2/"]
    detail = [u for u in first if not cr._looks_like_pagination(u, s)]
    lists = [u for u in first if cr._looks_like_pagination(u, s)]
    assert detail == ["https://x.com/a/1/", "https://x.com/a/2/"]
    assert lists == ["https://x.com/list?b=2&page=2"]


def test_pagination_collects_details_and_excludes_nav():
    # 페이지네이션 전략으로 여러 목록 페이지를 거쳐 상세 페이지를 모으고,
    # 관련 없는 링크(/product/)는 제외되는지 확인한다.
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
    # 무한스크롤 사이트에서 "더 보기"를 반복 확장해 상세 페이지들을 모으는지 확인한다.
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
    # 페이지네이션 사이트라도 strategy="single"을 명시하면 자동 판별을 건너뛰는지 확인한다.
    httpd, port = _start_server_dir("paginated_site")
    try:
        base = f"http://127.0.0.1:{port}"
        result = cr.crawl(f"{base}/list1.html", max_pages=20, strategy="single")
        assert result["strategy"] == "single"
    finally:
        httpd.shutdown()


def test_reveals_hidden_accordion_and_details_content():
    # 네이티브 <details>와 CSS로 접힌 아코디언 속 답변이 강제로 펼쳐져 텍스트에 포함되는지 확인한다.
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
    # 페이지네이션 전략에서도 max_pages 한도에 도달하면 멈추고 경고를 남기는지 확인한다.
    httpd, port = _start_server_dir("paginated_site")
    try:
        base = f"http://127.0.0.1:{port}"
        result = cr.crawl(f"{base}/list1.html", max_pages=1, strategy="pagination")
        assert len(result["pages"]) == 1
        assert any("max_pages" in w for w in result["warnings"])
    finally:
        httpd.shutdown()


def test_redirects_to_faq_menu_link_when_start_page_is_not_faq():
    # 시작 페이지가 FAQ로 보이지 않으면 nav의 "자주 묻는 질문" 링크를 찾아
    # 그 페이지로 옮겨가 수집하고, 원래 홈페이지의 다른 링크는 따라가지 않는지 확인한다.
    httpd, port = _start_server_dir("homepage_with_faq_link")
    try:
        base = f"http://127.0.0.1:{port}"
        result = cr.crawl(f"{base}/index.html", max_pages=10)
        urls = [p["url"] for p in result["pages"]]
        assert urls == [f"{base}/faq.html"]
        assert not any("product" in u or "about" in u for u in urls)
        assert result["faq_redirect_url"] == f"{base}/faq.html"
    finally:
        httpd.shutdown()


def test_raises_when_no_faq_page_or_menu_link_found():
    # 시작 페이지도 FAQ로 보이지 않고 FAQ 메뉴 링크도 없으면, 전체 크롤링 대신
    # 명확한 실패 메시지로 중단하는지 확인한다.
    httpd, port = _start_server_dir("homepage_no_faq_link")
    try:
        base = f"http://127.0.0.1:{port}"
        try:
            cr.crawl(f"{base}/index.html", max_pages=10)
            assert False, "expected RuntimeError"
        except RuntimeError as exc:
            assert "찾지 못했" in str(exc)
    finally:
        httpd.shutdown()


def test_faq_redirect_url_is_none_when_start_page_already_looks_like_faq():
    # 시작 페이지 자체가 이미 FAQ로 보이면 리다이렉트 없이 그대로 진행하는지 확인한다.
    httpd, port = _start_server()
    try:
        base = f"http://127.0.0.1:{port}"
        result = cr.crawl(f"{base}/index.html", max_pages=10)
        assert result["faq_redirect_url"] is None
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print(f"\n{len(tests)} tests passed.")

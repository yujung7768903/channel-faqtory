# channel-faqtory 크롤러 개선: 순회 전략 (게시판형 / 스크롤형 대응)

## 목적

`src/scripts/crawl.py`가 게시판형 FAQ(목록→상세 + 페이지네이션)와 무한스크롤/더보기형 목록에서도 답변이 있는 상세 페이지에 도달하도록 개선한다. verish.me 실행에서 드러난 실제 한계를 해결한다:

1. depth-1 크롤러가 페이지 상단 글로벌 네비게이션(상품 카테고리) 링크로 30페이지 상한을 채워, 답변이 있는 `/article/faq/...` 상세 페이지에 도달하지 못함.
2. FAQ 목록 페이지에는 질문 제목만 있고 답변이 없음 — 답변은 각 상세 페이지에 있고 목록은 페이지네이션으로 나뉨.

## 범위

- 대상: `src/scripts/crawl.py` (와 그에 딸린 테스트/fixture). 답변 추출 로직은 여전히 에이전트의 몫이며 `src/skills/faqtory/SKILL.md`의 추출 규칙은 바뀌지 않는다.
- `src/scripts/write_excel.py`는 변경 없음.
- `src/skills/faqtory/SKILL.md`는 최소 변경: 새 출력 필드(`strategy`)를 최종 요약에 포함하도록 5단계에 한 줄 추가. 크롤 호출 명령 자체는 그대로(새 기본값이 자동 적용됨).

## 핵심 통찰

시작 URL이 "목록"인지 "단순 페이지"인지 명시적으로 분기하지 않는다. 대신 **순회 전략(traversal strategy)** 3가지를 공통 원시동작 위에 얹고, 전략을 자동 감지하되 필요 시 사용자가 강제 지정한다. "스크롤"과 "게시판형"은 서로 다른 축이다 — 스크롤은 *한 페이지*를 끝까지 렌더링하는 공통 하위동작이고, 게시판형/무한스크롤은 *여러 페이지/항목*을 발견·순회하는 전략이다.

## 아키텍처

### 공통 원시동작 (모든 전략에 적용)

- `_scroll_to_bottom(page)` — 한 페이지를 끝까지 스크롤해 지연 로딩 콘텐츠를 렌더링 (기존 함수 유지).
- `_content_area_links(page, base_url, base_netloc)` — DOM에서 `<nav> <header> <footer> <aside>`를 제거한 뒤 남은 본문 영역의 같은 도메인 링크만 수집. **이 한 가지가 verish의 "네비게이션 링크가 상한을 채우는" 근본 원인을 없앤다.** 단순 Q&A 페이지에도 안전 — 본문 링크는 유지되고 네비 잡음만 빠진다.
- 상세 1홉 — 목록에서 얻은 상세 링크를 각각 1회 방문(스크롤 로딩 포함). **상세 페이지의 링크는 따라가지 않는다(1홉 고정)** — 크롤 폭발 방지.

### 세 가지 순회 전략

- **single** — 시작 페이지 로딩 + 본문영역 상세 링크 1홉. (오늘의 depth-1 동작 = 이 전략, 하위호환)
- **pagination** — 본문영역에서 페이지네이션 링크(`?page=N`, `?board_no=2&page=N`, `/page/N`, `rel="next"`)를 새 링크가 안 나올 때까지 순회 → 각 목록 페이지의 본문영역 상세 링크를 모아 1홉.
- **infinite** (무한스크롤/더보기) — 같은 URL에서 스크롤 및 "더보기"/"load more" 버튼 클릭을 콘텐츠가 더 늘지 않을 때까지 반복(반복 상한 있음) → 확장된 목록의 본문영역 상세 링크를 모아 1홉. 답변이 아코디언 등으로 인라인이면 상세 링크가 없고, 확장된 목록 페이지의 텍스트 자체가 콘텐츠가 된다.

### 전략 감지 + 오버라이드

`--strategy auto|single|pagination|infinite` (기본 `auto`). `auto` 판정 순서(시작 페이지를 로딩·스크롤한 상태에서):

1. 본문영역에 페이지네이션 링크가 있으면 → `pagination`
2. 아니고 "더보기" 버튼이 있거나 스크롤 시 콘텐츠가 계속 증가하면 → `infinite`
3. 그 외 → `single`

감지는 best-effort이므로 틀릴 수 있고, 그때 `--strategy`로 강제 지정한다.

## 데이터 흐름 / 출력 계약

입력: `crawl(start_url, max_pages=200, strategy="auto", page_timeout_ms=...)`. 출력 계약은 유지하되 투명성을 위해 `strategy` 필드를 추가한다:

```json
{
  "pages": [{"url": "...", "title": "...", "text": "..."}, ...],
  "warnings": ["..."],
  "strategy": "pagination"
}
```

CLI: `python3 src/scripts/crawl.py <url> [--max-pages N] [--strategy auto|single|pagination|infinite] [--page-timeout MS] [--output PATH]`.

## 경계조건 / 종료

전역 누적 시간제한(cumulative time budget)은 **두지 않는다** — 큰 사이트를 부당하게 잘라버리기 때문. 대신 두 가지로만 제어한다:

- **페이지 단위 타임아웃** (`--page-timeout`, 기존 `NAV_TIMEOUT`을 설정 가능하게 노출, 기본은 큰 페이지도 소화할 만큼 넉넉하게). 각 페이지 이동마다 리셋되므로, 크기가 큰 페이지도 각자 충분한 시간을 갖는다. 한 페이지가 이 시간 안에 안 열리면 그 페이지만 포기.
- **`--max-pages`** (기본 200) — 전체 수집 페이지 수 하드캡. verish는 목록+상세 합쳐 약 80~100페이지라 기존 30으로는 부족.
- **infinite 스크롤 반복 상한** — 무한루프 방지용(예: 스크롤/더보기 반복 최대 N회).

동작:
- 시작 URL 실패 → 기존대로 `RuntimeError` 발생 → CLI가 stderr 메시지 + exit 1로 중단(엑셀 생성 안 함).
- 개별 목록/상세 페이지 실패 → 스킵하고 나머지 계속, `warnings`에 기록.
- `max-pages` 도달 → 중단하고 `warnings`에 기록, 지금까지 모은 페이지 반환.
- 상세 링크 중복은 URL로 dedupe.

## 테스트

프레임워크 없이 assert 기반 자가 점검 스크립트(`python3 tests/test_crawl.py`) 유지. 로컬 정적 HTML fixture + 실제 Chromium 사용.

- **기존 단순 페이지 fixture** — `single`로 감지되어 오늘과 동일하게 index + 본문 링크(sub.html) 반환 (하위호환 회귀 방지).
- **페이지네이션 fixture** — 목록 page1(`<nav>`에 잡음 링크 + 본문에 상세 링크 + `?page=2` 링크) / page2(상세 링크 + next 없음) / 상세 페이지들(답변 포함). 검증: nav 링크 제외, 두 목록 페이지 모두 순회, 모든 상세 페이지 방문, 상세→상세 미추적, `strategy == "pagination"`.
- **infinite fixture** — 스크롤 또는 "더보기" 클릭 시 JS로 상세 링크가 추가되는 목록 페이지. 검증: 완전 확장 후 상세 1홉, `strategy == "infinite"`.
- **감지 + 오버라이드** — auto가 위 fixture들을 올바르게 분류하고, `--strategy`로 강제 지정 시 그 전략을 따르는지.
- **경계** — `--max-pages` 초과 시 중단 + 경고; 큰(느린) 페이지가 `--page-timeout` 내에서는 잘리지 않는지.

## 파일 구조

`src/scripts/crawl.py` 한 파일 유지(전략은 함수로 분리). 현재 ~117줄이며 이 개선으로 ~250~350줄 예상. 구현 중 400줄을 넘기면 전략 함수들을 `src/scripts/crawl_strategies.py`로 추출한다.

## 미결 사항 (구현 중 확정)

- `--page-timeout` 기본값(밀리초)과 infinite 반복 상한의 정확한 값.
- "더보기" 버튼 감지에 쓸 텍스트/셀렉터 패턴 집합(예: `더보기`, `more`, `load`, `다음`).
- 페이지네이션 링크 판정의 정확한 규칙(쿼리 파라미터 키 후보: `page`, `paged`, `pageNo`; 경로 패턴 `/page/N`).

# channel-faqtory

FAQ 관련 URL 하나로 채널톡(Channel Talk) FAQ 일괄 등록용 엑셀 파일을 자동 생성하는 Claude Code / Codex 겸용 플러그인입니다.

## 설치 요구사항

```bash
python3 -m pip install -r requirements.txt
python3 -m playwright install chromium
```

## 사용법

- **Claude Code**: 이 플러그인을 설치한 뒤 `/faqtory <url>` 형태로 호출하거나, "이 URL로 채널톡 FAQ 엑셀 만들어줘: <url>"과 같이 요청하세요.
- **Codex**: 동일한 `skills/faqtory` 스킬을 참조합니다. "이 URL로 채널톡 FAQ 엑셀 만들어줘: <url>"과 같이 요청하세요.

### 음성 녹음 FAQ 추출 (`faqtory-audio`)

고객 상담 통화 녹음을 모은 zip 파일로도 FAQ 엑셀을 만들 수 있습니다. "이 zip 파일로 채널톡 FAQ 엑셀 만들어줘: <zip 경로>"처럼 요청하세요.

### 캠페인 설정안 생성 (`channel-campaign`)

자연어 요청 한 문장으로 채널톡 마케팅 캠페인 설정안을 만듭니다. "최근 30일 방문 3회 이상인데 구매하지 않은 고객 대상으로 재방문 캠페인 만들어줘"처럼 요청하세요. 실제 캠페인을 생성/발송하지 않으며, 채널톡 에디터에 그대로 옮겨 담을 수 있는 Markdown 설정안 문서(`output/campaign-plan/`)까지만 만듭니다.

| 단계 | 담당 | 내용 |
|---|---|---|
| 1. 목표 파악 | 에이전트 | 요청에서 비즈니스 목표 추출, 목표가 특정 불가능할 정도로 모호할 때만 1회 질문 |
| 2~3. 11단계 설정안 작성 | 에이전트 (코드 아님) | 채널톡 캠페인 실제 필드(발송 매체/시작 이벤트/세그먼트/대기시간/추가 이벤트 필터/메시지/운영/KPI)에 맞춰 목표·고객 속성·이벤트 조건·세그먼트·제외 조건·발송 채널·메시지 후보·발송 시간·KPI·A/B 테스트를 채움 |
| 4. 다이어그램 작성 | 에이전트 | 발송 채널이 "채널톡 메시지"이고 분기가 필요할 때만 `flowchart TD`(위→아래) Mermaid 다이어그램 추가 |
| 5. 문서 생성 | 에이전트 | `output/campaign-plan/campaign_{slug}_{yyyyMMddHHmmss}.md`로 저장 |
| 6. 요약 보고 | 에이전트 | 생성된 파일 경로, 목표 요약, 가정/확인 필요 항목 보고 |

채널톡 캠페인에는 FAQ 엑셀 같은 공식 대량 임포트 포맷이 없어, 이 스킬은 문서 생성까지만 하고 실제 캠페인 생성/발송은 사람이 채널톡 에디터에서 직접 진행합니다.

### 채널톡 설치 자동화 & Open API 개발 지원 (`channel-develop`)

채널톡이 공식 제공하는 설치 MCP 서버(`channel-talk-integration`)를 이용해, "채널톡 설치해줘"처럼 자연어로 요청하면 현재 프로젝트에 위젯 설치·이벤트 연동·회원 정보 연동까지 대신 처리합니다. FAQ 엑셀 생성과 달리 프로젝트 코드를 직접 수정합니다. MCP 서버는 플러그인 루트의 `.mcp.json`에 번들되어 있어 플러그인을 설치/활성화하면 자동으로 기동되며, 최초 1회 MCP 서버 연결 승인이 필요합니다.

그 외에도 "유저챗 목록 가져오는 코드 짜줘", "웹훅 등록하는 스크립트 만들어줘"처럼 채널톡 Open API(`https://api.channel.io`, 문서: [api-doc.channel.works](https://api-doc.channel.works))를 사용하는 연동 코드 작성을 요청하면, 해당 OpenAPI 스펙을 참고해 인증(`x-access-key`/`x-access-secret`)·버전 헤더(`Channel-Version`)·rate limit을 반영한 코드를 작성해줍니다.

| 단계 | 담당 | 내용 |
|---|---|---|
| 1. 플러그인 루트 탐색 | 셸 | `faqtory`와 동일 |
| 2. 음성 전사 | `scripts/transcribe.py` | zip을 안전하게 압축 해제(zip-slip 방어) 후 faster-whisper(`small`)로 통화별 전사. 디코딩 실패 파일은 `warnings`에 기록 후 계속 진행. 오디오 파일이 하나도 없으면 즉시 중단, 엑셀 생성 안 함 |
| 3. FAQ 추출 | 에이전트 (코드 아님) | `faqtory`와 동일한 질문/답변 생성 규칙을 통화 transcript에 적용. 화자 분리는 하지 않으며, 문맥으로 질문/답변을 구분 |
| 4. 엑셀 생성 | `scripts/write_excel.py` | `faqtory`와 동일 (무수정), 저장 위치만 `bulk-fqa-from-audio/`로 분리 |
| 5. 요약 보고 | 에이전트 | 생성된 FAQ 수, 생성 파일 목록, 스킵된 통화 수 보고 |

로컬 전사이므로 API 호출 비용/횟수 제한이 없습니다. 처리 시간은 통화 길이와 CPU 성능에 비례합니다(모델을 더 정확한 것으로 바꾸고 싶으면 `--model-size medium` 등으로 오버라이드).

## 동작 방식

| 단계 | 담당 | 내용 |
|---|---|---|
| 1. 플러그인 루트 탐색 | 셸 | `CLAUDE_PLUGIN_ROOT` 환경 변수, Codex/Claude 플러그인 캐시 경로를 순서대로 확인해 `scripts/`가 있는 위치를 찾음 |
| 2. 크롤링 | `scripts/crawl.py` | 입력 URL과 같은 도메인의 depth-1 하위 페이지까지, 스크롤 지연 로딩 콘텐츠까지 수집(최대 30페이지). 단일/페이지네이션/무한스크롤 구조 자동 감지, 실패 페이지는 `warnings`에 기록 후 계속 진행. 크롤 자체가 실패(종료 코드 ≠ 0)하면 즉시 중단하고 엑셀은 만들지 않음 |
| 3. FAQ 추출 | 에이전트 (코드 아님) | 페이지를 URL 기준 중복 제거 후, 원문에서 대표 질문(`question1`), 항상 채우는 paraphrase 2개(`question2/3`), 근거 있을 때만 채우는 추가 변형(`question4~11`), 500자 이내 답변, 언어 코드, `publishState: unpublished` 생성. 고유 페이지 9개 이상이면 4개 배치로 나눠 서브에이전트 4개 병렬 실행 후 배치 간 중복도 재병합 |
| 4. 엑셀 생성 | `scripts/write_excel.py` | 공식 템플릿(`assets/faq_upload_template_ko.xlsx`)으로 엑셀 생성, 1,000행 초과 시 `faq_upload_1.xlsx`, `faq_upload_2.xlsx`처럼 자동 분할 |
| 5. 요약 보고 | 에이전트 | 생성된 FAQ 수, 생성 파일 목록, 스킵된 페이지 수, 감지된 크롤 전략(single/pagination/infinite) 보고 |

신규 FAQ 등록 전용이며(`id` 컬럼은 항상 빈 값), 생성 직후 사용자 검토 없이 파일을 만들고 요약 리포트를 보여줍니다.

### 3단계 상세: 서브에이전트 병렬 처리

| 고유 페이지 수 | 처리 방식 |
|---|---|
| 8개 이하 | 에이전트가 직접 순차 처리 |
| 9개 이상 | 4개 배치로 균등 분할 → `Agent` 도구(subagent_type: general-purpose)를 한 메시지에서 4번 동시 호출 |

각 서브에이전트는 (a) 추출 규칙 전문, (b) 담당 배치의 페이지 URL+원문, (c) 결과를 배치별 파일(`faqtory_entries_batch_<N>.json`)에 쓰라는 지시를 프롬프트로 받아 독립적으로 작업합니다. 모든 배치가 끝나면 결과를 합치고, 배치 경계를 넘어 같은/비슷한 질문이 있으면 한 번 더 병합해 최종 파일로 저장합니다.

### 3단계 상세: 질문(question1~11) 생성 규칙

| 필드 | 채우는 기준 |
|---|---|
| `question1` | 필수. 원문의 대표 질문을 100자 이내로 요약 |
| `question2`, `question3` | 항상 채움. 원문에 다른 표현이 없어도 같은 의미를 다른 문장으로 paraphrase 생성 |
| `question4`~`question11` | 조건부. 원문에 실제로 다르게 표현된 같은 질문이 있을 때만 채우고, 없으면 빈 값 유지 — 근거 없이 지어내지 않음 |

여러 페이지가 같거나 비슷한 질문을 다루면 하나의 항목으로 합쳐 중복 등록을 방지합니다.

## 알려진 한계 / 향후 개선 아이디어

- **숨은 아코디언/details 답변 미수집** — `<details>`나 CSS로 접힌 아코디언 안의 답변은 `inner_text()`가 화면에 보이는 텍스트만 읽어서 질문만 잡히고 답변이 빠지는 문제가 있었음. `scripts/crawl.py`의 `_reveal_hidden_content()`에서 모든 `<details>`를 강제로 열고, `display/visibility/height` 등을 `!important` CSS로 덮어써 숨은 요소를 노출시킨 뒤 텍스트를 추출하도록 수정함 (완료). 화면 밖으로 치워두는 `sr-only`류 트릭(`clip-path`, `position:-9999px`)은 아직 못 잡음 — 재발하면 그때 확장.
- **FAQ 전용 URL이 없는 사이트 자동 탐색** — 주어진 URL에 FAQ 링크가 없을 때(예: 모바일 랜딩 페이지) 사람이 직접 루트 도메인·robots.txt·게시판 메뉴를 탐색해 실제 FAQ 경로를 찾아야 했음. depth-1 크롤 결과가 빈약할 때(링크 수·본문 길이가 임계값 미만) nav/header/footer를 포함한 전체 링크에서 FAQ 관련 키워드(FAQ/자주/질문/고객센터/CS 등)를 후보로 자동 탐색하는 폴백을 추가하면 도움이 될 수 있음. 사이트마다 구조가 달라 완전 자동화는 어렵고, 상태코드 200을 반환하는 soft-404 페이지 판별도 함께 필요함. (미구현 — 1회만 관측, 재발 시 우선순위 재검토)
- **JS 클릭식(onclick/paging()) 페이지네이션 미지원** — `crawl.py`의 페이지네이션 감지는 URL 쿼리파라미터(`?page=`)나 `/page/N/` 경로 패턴만 인식함. `javascript:paging(...)`처럼 href 없이 클릭으로만 다음 페이지를 로드하는 게시판(Cafe24류 한국 쇼핑몰에서 흔함)은 못 따라감. `.paging`/`.pagination` 컨테이너 안의 숫자 링크를 순차 클릭하며 수집하는 로직을 무한스크롤 확장 로직과 유사하게 추가할 수 있음. (미구현 — 1회만 관측, 재발 시 우선순위 재검토)

## 로컬에서 플러그인 실행
설치
```shell
/plugin install channel-faqtory@channel-faqtory
```
삭제
```shell
/plugin uninstall channel-faqtory@channel-faqtory
```
# 개발 문서

`README.md`에는 사용자가 이 플러그인을 설치·사용하는 방법만 정리되어 있습니다. 이 문서는 유지보수·기여자를 위한 내부 동작 방식, 마켓플레이스 배포 절차, 알려진 한계를 다룹니다.

## 마켓플레이스 배포

이 리포지토리는 저장소 루트의 `.claude-plugin/marketplace.json`이 플러그인 루트 `src/`를 가리키고, `src/.claude-plugin/` 및 `src/.codex-plugin/` 매니페스트가 실제 플러그인을 정의합니다. GitHub에 푸시하는 것만으로 Claude Code와 Codex 양쪽에 배포할 수 있습니다. 추가로 만들어야 하는 파일은 없습니다 — `.claude-plugin/marketplace.json`, `src/.claude-plugin/plugin.json`, `src/.codex-plugin/plugin.json`이 이미 마켓플레이스/플러그인 정의 역할을 합니다.

```shell
git push origin main
```

버전을 올릴 때는 `src/.claude-plugin/plugin.json`과 `src/.codex-plugin/plugin.json`의 `version`을 함께 올리고, 필요하면 `claude plugin tag`로 릴리스 태그를 남기세요.

두 마켓플레이스 모두 **pull 방식**이라 push만으로 사용자 로컬이 자동 갱신되지 않습니다. 사용자가 아래 명령을 직접 실행해야 최신 버전을 받습니다.

- Claude Code: `claude plugin marketplace update` (또는 `claude plugin update channel-faqtory`)
- Codex: `codex plugin marketplace upgrade`

## 동작 방식

### `faqtory` 파이프라인

| 단계 | 담당 | 내용 |
|---|---|---|
| 1. 플러그인 루트 탐색 | 셸 | `CLAUDE_PLUGIN_ROOT` 환경 변수, Codex/Claude 플러그인 캐시 경로를 순서대로 확인해 `src/scripts/`가 있는 위치를 찾음 |
| 2. 크롤링 | `src/scripts/crawl.py` | 입력 URL과 같은 도메인의 depth-1 하위 페이지까지, 스크롤 지연 로딩 콘텐츠까지 수집(최대 30페이지). 단일/페이지네이션/무한스크롤 구조 자동 감지, 실패 페이지는 `warnings`에 기록 후 계속 진행. 크롤 자체가 실패(종료 코드 ≠ 0)하면 즉시 중단하고 엑셀은 만들지 않음 |
| 3. FAQ 추출 | 에이전트 (코드 아님) | 페이지를 URL 기준 중복 제거 후, 원문에서 대표 질문(`question1`), 항상 채우는 paraphrase 2개(`question2/3`), 근거 있을 때만 채우는 추가 변형(`question4~11`), 500자 이내 답변, 언어 코드, `publishState: unpublished` 생성. 고유 페이지 9개 이상이면 4개 배치로 나눠 서브에이전트 4개 병렬 실행 후 배치 간 중복도 재병합 |
| 4. 엑셀 생성 | `src/scripts/write_excel.py` | 공식 템플릿(`src/assets/faq_upload_template_ko.xlsx`)으로 엑셀 생성, 1,000행 초과 시 `faq_upload_1.xlsx`, `faq_upload_2.xlsx`처럼 자동 분할 |
| 5. 요약 보고 | 에이전트 | 생성된 FAQ 수, 생성 파일 목록, 스킵된 페이지 수, 감지된 크롤 전략(single/pagination/infinite) 보고 |

신규 FAQ 등록 전용이며(`id` 컬럼은 항상 빈 값), 생성 직후 사용자 검토 없이 파일을 만들고 요약 리포트를 보여줍니다.

#### 3단계 상세: 서브에이전트 병렬 처리

| 고유 페이지 수 | 처리 방식 |
|---|---|
| 8개 이하 | 에이전트가 직접 순차 처리 |
| 9개 이상 | 4개 배치로 균등 분할 → `Agent` 도구(subagent_type: general-purpose)를 한 메시지에서 4번 동시 호출 |

각 서브에이전트는 (a) 추출 규칙 전문, (b) 담당 배치의 페이지 URL+원문, (c) 결과를 배치별 파일(`faqtory_entries_batch_<N>.json`)에 쓰라는 지시를 프롬프트로 받아 독립적으로 작업합니다. 모든 배치가 끝나면 결과를 합치고, 배치 경계를 넘어 같은/비슷한 질문이 있으면 한 번 더 병합해 최종 파일로 저장합니다.

#### 3단계 상세: 질문(question1~11) 생성 규칙

| 필드 | 채우는 기준 |
|---|---|
| `question1` | 필수. 원문의 대표 질문을 100자 이내로 요약 |
| `question2`, `question3` | 항상 채움. 원문에 다른 표현이 없어도 같은 의미를 다른 문장으로 paraphrase 생성 |
| `question4`~`question11` | 조건부. 원문에 실제로 다르게 표현된 같은 질문이 있을 때만 채우고, 없으면 빈 값 유지 — 근거 없이 지어내지 않음 |

여러 페이지가 같거나 비슷한 질문을 다루면 하나의 항목으로 합쳐 중복 등록을 방지합니다.

### `faqtory-audio` 파이프라인

| 단계 | 담당 | 내용 |
|---|---|---|
| 1. 플러그인 루트 탐색 | 셸 | `faqtory`와 동일 |
| 2. 음성 전사 | `src/scripts/transcribe.py` | zip을 안전하게 압축 해제(zip-slip 방어) 후 faster-whisper(`small`)로 통화별 전사. 디코딩 실패 파일은 `warnings`에 기록 후 계속 진행. 오디오 파일이 하나도 없으면 즉시 중단, 엑셀 생성 안 함 |
| 3. FAQ 추출 | 에이전트 (코드 아님) | `faqtory`와 동일한 질문/답변 생성 규칙을 통화 transcript에 적용. 화자 분리는 하지 않으며, 문맥으로 질문/답변을 구분 |
| 4. 엑셀 생성 | `src/scripts/write_excel.py` | `faqtory`와 동일 (무수정), 저장 위치만 `output/bulk-fqa-from-audio/`로 분리 |
| 5. 요약 보고 | 에이전트 | 생성된 FAQ 수, 생성 파일 목록, 스킵된 통화 수 보고 |

### `channel-campaign` 파이프라인

| 단계 | 담당 | 내용 |
|---|---|---|
| 1. 목표 파악 | 에이전트 | 요청에서 비즈니스 목표 추출, 목표가 특정 불가능할 정도로 모호할 때만 1회 질문 |
| 2~3. 11단계 설정안 작성 | 에이전트 (코드 아님) | 채널톡 캠페인 실제 필드(발송 매체/시작 이벤트/세그먼트/대기시간/추가 이벤트 필터/메시지/운영/KPI)에 맞춰 목표·고객 속성·이벤트 조건·세그먼트·제외 조건·발송 채널·메시지 후보·발송 시간·KPI·A/B 테스트를 채움 |
| 4. 다이어그램 작성 | 에이전트 | 발송 채널이 "채널톡 메시지"이고 분기가 필요할 때만 `flowchart TD`(위→아래) Mermaid 다이어그램 추가 |
| 5. 문서 생성 | 에이전트 | `output/campaign-plan/campaign_{slug}_{yyyyMMddHHmmss}.md`로 저장 |
| 6. 요약 보고 | 에이전트 | 생성된 파일 경로, 목표 요약, 가정/확인 필요 항목 보고 |

### `channel-workflow` 파이프라인

| 단계 | 담당 | 내용 |
|---|---|---|
| 1. 시나리오 목표 파악 | 에이전트 | 요청에서 자동화 목적 추출, 목적이 특정 불가능할 정도로 모호할 때만 1회 질문 |
| 2~3. 9단계 설정안 작성 | 에이전트 (코드 아님) | 채널톡 워크플로우 실제 필드(트리거 9종/필터링/콘텐츠·다음단계·백그라운드 액션)에 맞춰 트리거·필터링·단계 체인·분기 조건·폴백을 채움 |
| 4. 다이어그램 작성 | 에이전트 | `flowchart TD`(위→아래) Mermaid 다이어그램, 이 스킬에서는 항상 필수. 노드 라벨 3줄(단계명/설명/액션종류), 분기 엣지는 아이콘+짧은 텍스트 |
| 5. 문서 생성 | 에이전트 | `output/workflow-plan/workflow_{slug}_{yyyyMMddHHmmss}.md`로 저장, 다이어그램이 최상단·액션 상세 표가 최하단 |
| 6. 요약 보고 | 에이전트 | 생성된 파일 경로, 목표 요약, 가정/확인 필요/범위 밖 항목 보고 |

두 스킬의 Mermaid 다이어그램 공통 스타일 규칙은 [`workflow-diagram-style.md`](workflow-diagram-style.md)에 정리되어 있습니다.

## 알려진 한계 / 향후 개선 아이디어

- **숨은 아코디언/details 답변 미수집** — `<details>`나 CSS로 접힌 아코디언 안의 답변은 `inner_text()`가 화면에 보이는 텍스트만 읽어서 질문만 잡히고 답변이 빠지는 문제가 있었음. `src/scripts/crawl.py`의 `_reveal_hidden_content()`에서 모든 `<details>`를 강제로 열고, `display/visibility/height` 등을 `!important` CSS로 덮어써 숨은 요소를 노출시킨 뒤 텍스트를 추출하도록 수정함 (완료). 화면 밖으로 치워두는 `sr-only`류 트릭(`clip-path`, `position:-9999px`)은 아직 못 잡음 — 재발하면 그때 확장.
- **FAQ 전용 URL이 없는 사이트 자동 탐색** — 주어진 URL에 FAQ 링크가 없을 때(예: 모바일 랜딩 페이지) 사람이 직접 루트 도메인·robots.txt·게시판 메뉴를 탐색해 실제 FAQ 경로를 찾아야 했음. depth-1 크롤 결과가 빈약할 때(링크 수·본문 길이가 임계값 미만) nav/header/footer를 포함한 전체 링크에서 FAQ 관련 키워드(FAQ/자주/질문/고객센터/CS 등)를 후보로 자동 탐색하는 폴백을 추가하면 도움이 될 수 있음. 사이트마다 구조가 달라 완전 자동화는 어렵고, 상태코드 200을 반환하는 soft-404 페이지 판별도 함께 필요함. (미구현 — 1회만 관측, 재발 시 우선순위 재검토)
- **JS 클릭식(onclick/paging()) 페이지네이션 미지원** — `crawl.py`의 페이지네이션 감지는 URL 쿼리파라미터(`?page=`)나 `/page/N/` 경로 패턴만 인식함. `javascript:paging(...)`처럼 href 없이 클릭으로만 다음 페이지를 로드하는 게시판(Cafe24류 한국 쇼핑몰에서 흔함)은 못 따라감. `.paging`/`.pagination` 컨테이너 안의 숫자 링크를 순차 클릭하며 수집하는 로직을 무한스크롤 확장 로직과 유사하게 추가할 수 있음. (미구현 — 1회만 관측, 재발 시 우선순위 재검토)

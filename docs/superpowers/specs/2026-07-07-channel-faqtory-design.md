# channel-faqtory: FAQ URL → 채널톡 일괄등록 엑셀 생성 플러그인

## 목적

FAQ 관련 URL 하나를 입력하면, 해당 페이지(및 필요 시 하위 페이지)를 수집해 채널톡(Channel Talk) FAQ 일괄 등록용 엑셀 파일(들)을 자동 생성하는 Claude Code / Codex 겸용 플러그인. 사람이 직접 FAQ 문서를 정리해 엑셀에 옮기는 수작업을 없애는 것이 목표.

## 범위

- 입력: FAQ 관련 URL 1개 (이미 Q&A로 정리된 헬프센터 페이지 또는 Q&A 구조가 없는 일반 정보성 페이지 모두 지원)
- 출력: `faq_upload_template_ko.xlsx` 형식을 따르는 엑셀 파일 1개 이상 (1,000행 초과 시 분할)
- 신규 등록 전용 — 기존 FAQ ID로 덮어쓰기 기능은 범위 밖 (YAGNI: 필요해지면 별도로 추가)
- 사용자 검토 단계 없음 — 수집 즉시 엑셀 생성 (건수가 많아 수동 검토가 비현실적이라는 판단)

## 아키텍처

3단계 파이프라인. 크롤링과 엑셀 작성은 결정론적 스크립트로, FAQ 추출(질문/답변 만들기)은 지금 세션을 실행 중인 에이전트(Claude Code 또는 Codex) 자신이 스킬 지침에 따라 직접 수행한다 — 별도 LLM API 호출/키 설정이 불필요하다.

```
URL 입력
  │
  ▼
src/scripts/crawl.py  (Playwright 번들 의존성)
  - 같은 도메인 + depth 1 (시작 페이지에서 발견된 링크까지만 따라감)
  - 각 페이지에서 스크롤을 반복해(높이 변화 없을 때까지) 지연 로딩 콘텐츠까지 수집
  - 최대 페이지 수 상한 (기본 30) — 초과 시 중단하고 경고와 함께 계속 진행
  - 페이지별 실패는 스킵하고 나머지 계속 (경고 목록에 기록)
  - 출력: [{url, title, text}, ...] 형태의 JSON
  │
  ▼
에이전트 추출 (스킬 지침을 따르는 에이전트 자신, 코드 아님)
  - question1: 대표 질문 (필수)
  - question2, question3: 원문에 명시적 변형이 없어도 표현을 다르게 바꿔 paraphrase로 항상 채움
  - question4~11: 원문에 실제 근거가 있는 경우에만 채움 (없으면 비움 — 지어내지 않음)
  - answer: plaintext, 원문 의미를 보존하며 500자 이내로 "요약"해서 작성 (자르기 아님 — 처음부터 길이에 맞춰 생성)
  - question 각 100자 이내로 "요약"해서 작성
  - language: 원문 언어 자동 감지 (ko/en/ja 등)
  - publishState: 기본값 "unpublished" (사람 검토 없이 자동 생성되므로, 채널톡 관리자에서 확인 후 공개하도록 안전한 기본값)
  - id: 항상 비움 (신규 등록 전용)
  - 동일/유사 질문은 중복 제거
  - 출력: 구조화된 FAQ 항목 JSON
  │
  ▼
src/scripts/write_excel.py (openpyxl, 결정론적)
  - 번들된 공식 템플릿(src/assets/faq_upload_template_ko.xlsx)을 베이스로 각 출력 파일을 생성 (Guide/Example 시트 포함, 공식 형식 그대로 유지)
  - question(각 100자)/answer(500자) 초과 시 하드컷 — 에이전트가 이미 요약해서 채우는 것이 기본 경로이며, 이건 마지막 안전판
  - 1,000행 초과 시 여러 파일로 분할: faq_upload_1.xlsx, faq_upload_2.xlsx, ... (파일마다 헤더 포함, 최대 1,000행)
  - 실행 후 요약 출력: 생성된 FAQ 수, 스킵된 페이지 수, 하드컷 발생 건수, 생성된 파일 목록
```

## 플러그인 패키징

크롤러/엑셀 스크립트와 템플릿 자산은 공용으로 한 벌만 유지하고, 각 도구는 동일한 워크플로 지침을 담은 얇은 진입점만 갖는다.

- **Claude Code**: `.claude-plugin/marketplace.json` + Skill(`src/skills/faqtory/SKILL.md`)에 전체 워크플로와 추출 규칙(Guide 시트 규칙 반영) 기술, `/faqtory <url>` 형태로 호출
- **Codex**: `.codex/prompts/faqtory.md`에 동일한 워크플로 지침 기술, 같은 `src/scripts/`, `src/assets/` 참조
- **공용 자산**: `src/scripts/crawl.py`, `src/scripts/write_excel.py`, `src/assets/faq_upload_template_ko.xlsx`, Playwright 의존성 명시 (설치 요구사항 포함)

## 오류 처리 & 경계 조건

- URL 접속 불가/타임아웃 → `crawl.py` 비정상 종료, 에이전트가 실패를 사용자에게 보고, 엑셀 생성 안 함
- 서브페이지 개별 실패 → 스킵, 나머지 계속, 최종 요약에 스킵 목록 표시
- 추출 가능한 FAQ가 0건 → 빈 엑셀을 만들지 않고 사용자에게 보고
- 요약 리포트는 검토 단계가 없는 것을 보완하기 위해 항상 표시 (생성 건수/스킵/하드컷 현황)

## 테스트

- `crawl.py`: 로컬 정적 HTML fixture(스크롤 시 JS로 콘텐츠가 추가되는 페이지 포함)로 depth-1 링크 수집과 스크롤 로딩 캡처를 검증하는 최소 스크립트 (assert 기반, 프레임워크 없음)
- `write_excel.py`: 템플릿 구조 보존, 1,000행 경계 분할(1001건 → 2개 파일), 하드컷 안전판 동작을 검증하는 최소 스크립트 (assert 기반, 프레임워크 없음)

## 미결 사항 (구현 중 확정)

- 최대 페이지 수 상한의 정확한 기본값 (임시로 30 제안)
- Codex 커스텀 프롬프트 파일의 정확한 디렉토리/호출 규약 (버전별로 다를 수 있어 구현 단계에서 확인 필요)

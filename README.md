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

## 동작 방식

1. `scripts/crawl.py`가 입력 URL과 같은 도메인의 depth-1 하위 페이지까지, 스크롤로 지연 로딩되는 콘텐츠까지 수집합니다 (최대 30페이지).
2. 에이전트가 수집된 텍스트를 읽고 채널톡 FAQ 템플릿 규칙에 맞춰 질문/답변을 만듭니다.
3. `scripts/write_excel.py`가 공식 템플릿(`assets/faq_upload_template_ko.xlsx`) 형식으로 엑셀 파일을 생성합니다. 1,000행을 넘으면 여러 파일로 나눕니다.

신규 FAQ 등록 전용이며(`id` 컬럼은 항상 빈 값), 생성 직후 사용자 검토 없이 파일을 만들고 요약 리포트를 보여줍니다.

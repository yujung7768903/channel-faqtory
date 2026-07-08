---
name: faqtory
description: FAQ URL을 입력하면 페이지(및 하위 페이지)를 수집해 채널톡(Channel Talk) FAQ 일괄 등록용 엑셀 파일을 생성합니다.
---

# channel-faqtory

FAQ 관련 URL 하나로 채널톡 FAQ 일괄 등록용 엑셀 파일을 자동 생성합니다.

## Instructions

1. **플러그인 루트 찾기**

```bash
PLUGIN_ROOT=""
for d in "$CLAUDE_PLUGIN_ROOT" \
         "$HOME/.codex/plugins/cache"/*/channel-faqtory/*/ \
         "$HOME/.claude/plugins/cache"/*/channel-faqtory/*/; do
  [ -n "$d" ] && [ -d "$d/scripts" ] && PLUGIN_ROOT="$d" && break
done
[ -z "$PLUGIN_ROOT" ] && { echo "[Error] channel-faqtory plugin root not found."; exit 1; }
```

2. **URL 크롤링** (같은 도메인, depth 1, 스크롤 로딩 포함, 최대 30페이지)

```bash
python3 "$PLUGIN_ROOT/scripts/crawl.py" "<사용자가 입력한 URL>" --output /tmp/faqtory_pages.json
```

- 종료 코드가 0이 아니면 사용자에게 실패를 보고하고 중단하세요 (엑셀을 생성하지 마세요).
- 결과 JSON의 `warnings` 배열에 담긴 스킵된 페이지는 최종 요약에 포함하세요.

3. **FAQ 추출** (에이전트 스스로 수행 — 코드 아님)

`/tmp/faqtory_pages.json`의 각 `pages[].text`를 읽고, 다음 규칙으로 FAQ 항목을 만드세요:

- `question1`: 대표 질문 (필수, 100자 이내로 요약)
- `question2`, `question3`: 원문에 명시적 변형이 없어도 표현을 다르게 바꿔 paraphrase로 항상 채움 (각 100자 이내)
- `question4`~`question11`: 원문에 실제 근거(다른 표현의 질문)가 있는 경우에만 채움, 없으면 비움 — 지어내지 마세요
- `answer`: plaintext, 원문 의미를 보존하며 500자 이내로 요약 (자르지 말고 처음부터 길이에 맞게 요약)
- `language`: 원문 언어를 자동 감지해 ISO 639-1 코드로 채움 (ko/en/ja 등)
- `publishState`: 항상 `"unpublished"` (사람 검토 전 자동 공개 방지)
- 여러 페이지에서 동일/유사한 질문은 하나로 합치세요 (중복 제거)

추출한 각 항목을 `{"questions": [...], "answer": "...", "language": "...", "publishState": "unpublished"}` 형태의 JSON 배열로 만들어 `/tmp/faqtory_entries.json`에 저장하세요.

추출된 FAQ가 0건이면 사용자에게 보고하고 4단계를 건너뛰세요 (빈 엑셀을 생성하지 마세요).

4. **엑셀 생성**

```bash
python3 "$PLUGIN_ROOT/scripts/write_excel.py" /tmp/faqtory_entries.json \
  --template "$PLUGIN_ROOT/assets/faq_upload_template_ko.xlsx" \
  --output-prefix ./faq_upload
```

- 1,000행 초과 시 자동으로 여러 파일(`faq_upload_1.xlsx`, `faq_upload_2.xlsx`, ...)로 분할됩니다.
- 표준출력의 JSON(`{"files": [...], "count": N}`)을 파싱해 생성된 파일 목록을 확인하세요.

5. **요약 보고**

생성된 FAQ 수, 생성된 파일 목록, 스킵된 페이지 수, (있다면) 하드컷 발생 건수를 사용자에게 보고하세요.
- 크롤 결과 JSON의 `strategy` 값(single/pagination/infinite)을 최종 요약에 함께 보고하세요.

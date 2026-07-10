---
name: faqtory
description: FAQ URL을 입력하면 페이지(및 하위 페이지)를 수집해 채널톡(Channel Talk) FAQ 일괄 등록용 엑셀 파일을 생성합니다.
---

# channel-faqtory

FAQ 관련 URL 하나로 채널톡 FAQ 일괄 등록용 엑셀 파일을 자동 생성합니다.

## Instructions

**진행 상황 안내는 항상 한국어로.** 크롤링 진행, 도구 설치/환경 문제, 추출 진행, 경고 등 모든 중간 과정 메시지를 한국어로 출력하세요 (최종 요약뿐 아니라 중간 과정 전부).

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

- 입력 URL 자체가 FAQ로 보이지 않으면(제목·본문에 FAQ 신호가 없으면), 크롤러가 먼저
  nav를 포함한 페이지 전체에서 "FAQ"/"자주 묻는 질문" 메뉴 링크를 찾아 그 페이지로
  옮겨간 뒤 순회합니다. 그런 메뉴 링크조차 없으면 홈페이지 전체를 훑지 않고
  즉시 실패로 종료됩니다(종료 코드 1, stderr에 "FAQ 작성에 적합한 페이지를 찾지
  못했습니다. FAQ 전용 페이지가 있는지 확인해 주세요." 메시지).
- 종료 코드가 0이 아니면 stderr 메시지를 그대로(또는 자연스럽게 한국어로) 사용자에게
  전달하고 중단하세요 (엑셀을 생성하지 마세요).
- 결과 JSON의 `faq_redirect_url`이 있으면(메뉴 링크를 따라간 경우), 어느 페이지로
  옮겨가 수집했는지 진행 상황 안내에 포함하세요.
- 결과 JSON의 `warnings` 배열에 담긴 스킵된 페이지는 최종 요약에 포함하세요.

3. **FAQ 추출** (에이전트가 수행 — 코드 아님. 페이지가 많으면 서브에이전트로 병렬 처리)

`/tmp/faqtory_pages.json`의 `pages[]`를 URL 기준으로 중복 제거하세요 (같은 게시글이 목록 경로 차이로 중복 수집될 수 있음).

각 고유 페이지의 `text`에서 다음 규칙으로 FAQ 항목을 만드세요:

- `question1`: 대표 질문 (필수). 원문에 있는 질문 문구(예: "Q. ..." 형태의 제목)를 최대한 그대로 사용하세요 — 의역/재작성 금지. 100자를 넘을 때만 앞부분 위주로 줄이세요.
- `question2`, `question3`: 원문에 명시적 변형이 없어도 표현을 다르게 바꿔 paraphrase로 항상 채움 (각 100자 이내)
- `question4`~`question11`: 원문에 실제 근거(다른 표현의 질문)가 있는 경우에만 채움, 없으면 비움 — 지어내지 마세요
- `answer`: plaintext. 원문이 500자 이내면 그대로 사용하고, 넘을 때만 원문 의미를 보존하며 500자 이내로 요약 (자르지 말고 처음부터 길이에 맞게 요약)
- `language`: 원문 언어를 자동 감지해 ISO 639-1 코드로 채움 (ko/en/ja 등)
- `publishState`: 항상 `"unpublished"` (사람 검토 전 자동 공개 방지)
- 여러 페이지에서 동일/유사한 질문은 하나로 합치세요 (중복 제거)

**병렬 처리 (고유 페이지 9개 이상일 때)**: 최종 결과는 크롤러가 감지한 페이지 순서(= 중복 제거 후 `pages[]`에 남은 순서)를 그대로 유지해야 합니다. 고유 페이지를 4개 배치로 나눌 때 **반드시 원래 순서를 유지한 연속 구간(예: 페이지 0~17, 18~35, ...)으로 자르세요 — `i % 4` 같은 라운드로빈 분할은 최종 병합 시 순서가 뒤섞이므로 금지**. 한 메시지에서 `Agent` 도구(subagent_type: general-purpose)를 4번 동시 호출해 배치마다 하나씩 위임하세요. 각 서브에이전트 프롬프트에는 (a) 위 추출 규칙 전문, (b) 해당 배치의 페이지 URL+text 원문(원래 순서 그대로, 또는 `/tmp/faqtory_pages.json`에서 처리할 URL 목록), (c) 입력 순서를 유지한 채 결과를 `{"questions": [...], "answer": "...", "language": "...", "publishState": "unpublished"}` 형태의 JSON 배열로 만들어 `/tmp/faqtory_entries_batch_<N>.json`에 Write하라는 지시를 포함하세요. 고유 페이지가 8개 이하면 이 단계를 생략하고 에이전트가 직접 처리하세요.

각 서브에이전트 프롬프트에 다음 두 가지를 반드시 포함하세요 (실측상 가장 빠르고 정확했던 방식):

- **원문 전체를 stdout에 출력하거나 별도 정제 파일로 옮기지 말고**, 필요한 것만 targeted하게 확인하세요 — 각 페이지 텍스트 길이 확인, 의심되는 URL쌍의 텍스트가 완전히 동일한지 확인하는 정도로 충분합니다. 원문 전체를 반복 출력하면 컨텍스트/토큰만 늘어나고 느려집니다.
- 중복 페이지 제거는 파이썬에서 `text` 값을 `set()`으로 비교하는 등 프로그램적 완전 일치 비교로 하세요 (같은 글이 `/id/`와 `/id/page/1/`처럼 URL만 다르게 중복 수집되는 경우가 흔합니다).
- 이 단계에서 만드는 모든 임시 스크립트/파일(예: 결과를 짜맞추는 헬퍼 스크립트)은 **배치 번호가 들어간 고유 파일명**(`build_entries_batch<N>.py` 등)을 쓰세요. 4개 서브에이전트가 같은 scratchpad 디렉토리를 공유하므로, `build_entries.py`처럼 일반적인 이름을 쓰면 서로 덮어쓰거나 "파일을 먼저 Read해야 함" 에러로 충돌합니다.

병렬 처리를 했다면 `/tmp/faqtory_entries_batch_1.json`부터 `_4.json`까지 **배치 번호 순서대로(1→2→3→4)** 이어붙여 합치세요 (각 배치 내부 순서도 유지) — 이렇게 하면 전체 순서가 원래 크롤링 순서와 같아집니다. 배치 경계를 넘어 동일/유사한 질문이 있으면 한 번 더 병합하되, 병합 시에는 더 먼저 등장한 항목의 위치를 유지하세요. 최종 결과를 `/tmp/faqtory_entries.json`으로 저장하세요. 병렬 처리를 하지 않았다면 처음부터 이 경로에 직접 저장하세요.

`/tmp/faqtory_entries.json`을 저장한 직후, 같은 자리에서 전체 항목의 `language` 값 중 가장 많이 등장한 ISO 639-1 코드(동률이면 먼저 등장한 언어)를 `/tmp/faqtory_lang.txt`에 줄바꿈 없이 저장하세요 (4단계 파일명에 재사용 — 다시 셀 필요 없게).

추출된 FAQ가 0건이면 사용자에게 보고하고 4단계를 건너뛰세요 (빈 엑셀을 생성하지 마세요).

4. **엑셀 생성**

프로젝트 루트에 `output/bulk-fqa-from-url/` 디렉터리를 만들고, 그 안에 `fqa_{lang}_{yyyyMMddHHmmss}.xlsx` (실행 시각 기준)로 저장하세요. `{lang}`은 3단계에서 저장해 둔 `/tmp/faqtory_lang.txt` 값을 그대로 씁니다 (다시 셀 필요 없음).

```bash
mkdir -p ./output/bulk-fqa-from-url
TS="$(date +%Y%m%d%H%M%S)"
LANG_CODE="$(cat /tmp/faqtory_lang.txt)"
python3 "$PLUGIN_ROOT/scripts/write_excel.py" /tmp/faqtory_entries.json \
  --template "$PLUGIN_ROOT/assets/faq_upload_template_ko.xlsx" \
  --output-prefix "./output/bulk-fqa-from-url/fqa_${LANG_CODE}_${TS}"
```

- 1,000행 초과 시 자동으로 여러 파일(`fqa_${LANG_CODE}_${TS}_1.xlsx`, `fqa_${LANG_CODE}_${TS}_2.xlsx`, ...)로 분할됩니다.
- 표준출력의 JSON(`{"files": [...], "count": N}`)을 파싱해 생성된 파일 목록을 확인하세요.

5. **요약 보고**

생성된 FAQ 수, 생성된 파일 목록, 스킵된 페이지 수, (있다면) 하드컷 발생 건수를 사용자에게 보고하세요.
- 크롤 결과 JSON의 `strategy` 값(single/pagination/infinite)을 최종 요약에 함께 보고하세요.

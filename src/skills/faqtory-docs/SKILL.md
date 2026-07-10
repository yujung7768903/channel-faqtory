---
name: faqtory-docs
description: 고객 상담 매뉴얼을 프린트한 이미지나 PDF 문서(폴더 또는 zip 경로)를 입력하면 채널톡(Channel Talk) FAQ 일괄 등록용 엑셀 파일을 생성합니다.
---

# channel-faqtory-docs

고객 상담 매뉴얼을 촬영/스캔한 이미지나 PDF(폴더 또는 zip 경로) 하나로 채널톡 FAQ 일괄 등록용 엑셀 파일을 자동 생성합니다. OCR을 쓰지 않고, Read 도구로 이미지/PDF를 직접 시각적으로 읽어 FAQ를 추출합니다.

## Instructions

**진행 상황 안내는 항상 한국어로.** 스캔 진행, 도구 설치/환경 문제, 추출 진행, 경고 등 모든 중간 과정 메시지를 한국어로 출력하세요 (최종 요약뿐 아니라 중간 과정 전부).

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

2. **문서 스캔** (폴더 또는 zip 경로 자동 판별 + 이미지/PDF 목록화 + PDF 페이지 청크 분할)

```bash
python3 "$PLUGIN_ROOT/scripts/scan_docs.py" "<사용자가 입력한 폴더 또는 zip 경로>" --output /tmp/faqtory_docs_manifest.json
```

- 입력 경로가 `.zip`으로 끝나면 zip으로, 아니면 폴더로 처리합니다.
- 종료 코드가 0이 아니면 사용자에게 실패를 보고하고 중단하세요 (엑셀을 생성하지 마세요). 실패 사유가 "no image or PDF files found"(이미지/PDF 없음)이면, zip 안에 스캔 매뉴얼이 아니라 통화 녹음이 들어있는 것일 수 있으니 `faqtory-audio` 스킬을 대신 시도하라고 안내하세요.
- 결과 JSON의 `warnings` 배열(스킵된 파일, 손상된 PDF, 항목 개수 상한 도달 등)은 최종 요약에 포함하세요.

3. **텍스트 보존 여부 확인**

FAQ 추출을 시작하기 전, `AskUserQuestion` 도구로 다음을 사용자에게 물어보세요:

"읽은 내용을 파일로 남기고, 변환된 FAQ에 참고한 문서 위치를 남길까요?"

- 옵션 1 (기본값, 추천으로 표시): "아니요, 그냥 진행" — 텍스트 파일을 저장하지 않고 출처도 남기지 않습니다 (기존 동작 그대로).
- 옵션 2: "예, 텍스트와 출처를 남겨주세요" — 4단계에서 항목별로 읽은 내용을 텍스트 파일로 저장하고, 엑셀에 요약 시트로 출처를 남깁니다.

이 응답을 기억해 두었다가 4, 5단계에서 그대로 적용하세요. (참고: 텍스트 파일 저장은 이미 Read로 읽은 내용을 옮겨 적는 것뿐이라 이미지를 다시 읽거나 OCR을 도는 것이 아니므로, 속도에 미치는 영향은 미미합니다.)

4. **FAQ 추출** (에이전트가 수행 — 코드 아님. 항목이 많으면 서브에이전트로 병렬 처리)

`/tmp/faqtory_docs_manifest.json`의 `items[]` 각 항목에 대해, **반드시 Read 도구로 `item.path`를 직접 읽어야 합니다** (`type`이 `"pdf"`이면 `pages: item.pages`를 함께 전달). 파일명만 보고 내용을 추측하지 말고, 실제로 이미지/PDF 페이지를 시각적으로 읽은 뒤 그 내용을 바탕으로 FAQ 항목을 만드세요:

- `question1`: 대표 질문 (필수). 매뉴얼 페이지에 "Q. ..." 같은 명시적 고객 질문 형태가 있으면 최대한 그대로 사용하세요. 없으면 그 페이지의 실제 주제/항목에 근거해 자연스러운 고객 질문을 구성하세요 — 페이지에 없는 사실을 지어내지 마세요. 100자를 넘을 때만 앞부분 위주로 줄이세요.
- `question2`, `question3`: 원문에 명시적 변형이 없어도 표현을 다르게 바꿔 paraphrase로 항상 채움 (각 100자 이내)
- `question4`~`question11`: 페이지에 실제 근거(다른 표현의 질문)가 있는 경우에만 채움, 없으면 비움 — 지어내지 마세요
- `answer`: plaintext. 매뉴얼에 나온 실제 안내/응대 지침을 바탕으로, 500자 이내면 그대로 사용하고 넘을 때만 원문 의미를 보존하며 500자 이내로 요약
  - **숫자·날짜·기간·법조문처럼 경계값이 중요한 표현은 절대 의역하지 말고 원문 문구를 그대로 인용하세요.** 예: "출국 다음날부터 입국 전날까지"를 "출국한 날부터 입국하는 날까지"처럼 당일 포함 여부가 바뀌는 식으로 풀어 쓰면 안 됩니다 — 일반 설명은 요약해도 되지만 기산점·마감일·수치·조항 번호는 페이지에 적힌 그대로 옮기세요.
- `language`: 페이지 내용에서 자동 감지한 ISO 639-1 코드
- `publishState`: 항상 `"unpublished"` (사람 검토 전 자동 공개 방지)
- 여러 항목에서 동일/유사한 질문은 하나로 합치세요 (중복 제거)

**(3단계에서 "예"를 선택한 경우에만)** 각 항목을 Read로 읽은 직후, 그 내용을 바탕으로 텍스트를 `./output/bulk-fqa-from-docs/text/<원본 파일명 stem>.txt`로 Write하세요 (PDF 청크처럼 같은 파일에서 여러 항목이 나올 경우 `<stem>_p<시작페이지>-<끝페이지>.txt`처럼 겹치지 않게 구분). 그리고 각 항목에서 몇 건의 FAQ가 나왔는지 메모해 두었다가, `/tmp/faqtory_entries.json` 저장 직후 같은 자리에서 `/tmp/faqtory_docs_sources.json`에 다음 형태로 저장하세요 (faqtory-audio 스킬의 `transcribe.py` `file_statuses`와 동일한 포맷이며, write_excel.py가 `--transcript-json`으로 그대로 지원합니다):

```json
{"file_statuses": [{"file": "<원본 파일명>", "status": "텍스트: output/bulk-fqa-from-docs/text/<stem>.txt · FAQ <N>건"}, ...]}
```

**병렬 처리 (항목 9개 이상일 때)**: 최종 결과는 manifest의 `items[]` 순서를 그대로 유지해야 합니다. 4개 배치로 나눌 때 **반드시 원래 순서를 유지한 연속 구간으로 자르세요 — 라운드로빈 분할 금지**. 한 메시지에서 `Agent` 도구(subagent_type: general-purpose)를 4번 동시 호출해 배치마다 하나씩 위임하세요. 각 서브에이전트 프롬프트에는 다음을 반드시 포함하세요:

(a) 위 추출 규칙 전문
(b) 해당 배치의 항목 목록(path, type, pages — 원래 순서 그대로)
(c) **배치 내 모든 항목에 대해 Read 도구를 직접 호출해야 한다는 지시** (`type`이 `"pdf"`이면 `pages`도 함께 전달) — 이 단계를 생략하면 안 됩니다. 전체 추출 품질이 서브에이전트가 실제로 페이지를 시각적으로 읽는지에 달려 있습니다.
(d) 입력 순서를 유지한 채 결과를 `{"questions": [...], "answer": "...", "language": "...", "publishState": "unpublished"}` 형태의 JSON 배열로 만들어 `/tmp/faqtory_entries_batch_<N>.json`에 Write하라는 지시
(e) **3단계에서 "예"를 선택했을 때만**: 위 텍스트 저장 지시와, 배치별 출처를 `{"file_statuses": [...]}` 형태로 `/tmp/faqtory_docs_sources_batch_<N>.json`에 Write하라는 지시

4개 서브에이전트가 같은 scratchpad 디렉토리를 공유하므로, 이 단계에서 만드는 임시 스크립트/파일은 배치 번호가 들어간 고유 파일명을 쓰세요 (다른 배치와 충돌 방지). 항목이 8개 이하면 병렬 처리 단계를 생략하고 에이전트가 직접 처리하세요.

병렬 처리를 했다면 `/tmp/faqtory_entries_batch_1.json`부터 `_4.json`까지 배치 번호 순서대로(1→2→3→4) 이어붙여 합치세요 (각 배치 내부 순서도 유지). 배치 경계를 넘어 동일/유사한 질문이 있으면 한 번 더 병합하되, 병합 시에는 더 먼저 등장한 항목의 위치를 유지하세요. 최종 결과를 `/tmp/faqtory_entries.json`으로 저장하세요. 병렬 처리를 하지 않았다면 처음부터 이 경로에 직접 저장하세요. ("예"를 선택했다면 `/tmp/faqtory_docs_sources_batch_1.json`부터 `_4.json`까지도 같은 순서로 이어붙여 `/tmp/faqtory_docs_sources.json`으로 저장하세요.)

`/tmp/faqtory_entries.json`을 저장한 직후, 같은 자리에서 전체 항목의 `language` 값 중 가장 많이 등장한 ISO 639-1 코드(동률이면 먼저 등장한 언어)를 `/tmp/faqtory_lang.txt`에 줄바꿈 없이 저장하세요.

추출된 FAQ가 0건이면 사용자에게 보고하고 5단계를 건너뛰세요 (빈 엑셀을 생성하지 마세요).

**이 단계(추출 규칙)를 수정했다면**, `tests/fixtures/faqtory_docs/`의 픽스처 이미지로 위 절차를 실제로 한 번 돌려 `/tmp/faqtory_entries.json`을 만든 뒤 아래로 회귀를 점검하세요 (LLM 호출이 필요해 pytest 자동 실행 대상이 아님 — 프롬프트를 고칠 때만 수동으로 돌리는 체크입니다):

```bash
python3 "$PLUGIN_ROOT/scripts/verify_docs_extraction.py" /tmp/faqtory_entries.json \
  --facts tests/fixtures/faqtory_docs/expected_facts.json
```

5. **엑셀 생성**

프로젝트 루트에 `output/bulk-fqa-from-docs/` 디렉터리를 만들고, 그 안에 `fqa_{lang}_{yyyyMMddHHmmss}.xlsx` (실행 시각 기준)로 저장하세요. 3단계에서 "예"를 선택했다면 `output/bulk-fqa-from-docs/text/`도 함께 만들고 `--transcript-json`으로 출처 요약 시트를 추가하세요.

```bash
mkdir -p ./output/bulk-fqa-from-docs
TS="$(date +%Y%m%d%H%M%S)"
LANG_CODE="$(cat /tmp/faqtory_lang.txt)"
EXTRA_ARGS=()
if [ "<3단계 응답이 '예'였다면>" = "예" ]; then
  mkdir -p ./output/bulk-fqa-from-docs/text
  EXTRA_ARGS+=(--transcript-json /tmp/faqtory_docs_sources.json)
fi
python3 "$PLUGIN_ROOT/scripts/write_excel.py" /tmp/faqtory_entries.json \
  --template "$PLUGIN_ROOT/assets/faq_upload_template_ko.xlsx" \
  --output-prefix "./output/bulk-fqa-from-docs/fqa_${LANG_CODE}_${TS}" \
  "${EXTRA_ARGS[@]}"
```

- 1,000행 초과 시 자동으로 여러 파일로 분할됩니다.
- 표준출력의 JSON(`{"files": [...], "count": N}`)을 파싱해 생성된 파일 목록을 확인하세요.

6. **요약 보고**

생성된 FAQ 수, 생성된 파일 목록, manifest의 `warnings`에 담긴 스킵된 파일/손상된 PDF, 항목 개수 상한(`MAX_ITEMS`)으로 인해 제외된 파일이 있는지를 사용자에게 보고하세요. 3단계에서 "예"를 선택했다면 텍스트 파일이 저장된 위치(`output/bulk-fqa-from-docs/text/`)와 엑셀의 "요약" 시트에서 출처를 확인할 수 있다는 점도 함께 안내하세요.

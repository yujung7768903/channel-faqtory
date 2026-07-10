---
name: faqtory-audio
description: 고객 상담 통화 녹음이 담긴 zip 파일 경로를 입력하면 음성을 전사해 채널톡(Channel Talk) FAQ 일괄 등록용 엑셀 파일을 생성합니다.
---

# channel-faqtory-audio

고객 상담 통화 녹음 zip 하나로 채널톡 FAQ 일괄 등록용 엑셀 파일을 자동 생성합니다.

## Instructions

**진행 상황 안내는 항상 한국어로.** 압축 해제/전사 진행, 도구 설치/환경 문제, 추출 진행, 경고 등 모든 중간 과정 메시지를 한국어로 출력하세요 (최종 요약뿐 아니라 중간 과정 전부).

**입력 파싱 (ARGUMENTS)**: ARGUMENTS는 `<zip 경로>`에 이어 목표 처리 시간 옵션을 선택적으로 포함할 수 있습니다. `--time-budget-min 10|20|30` 형식이나 "10분"/"20분"/"30분" 같은 자연어 표현을 인식하세요. 값이 있으면 유효성만 확인하고(10/20/30 중 하나가 아니면 가장 가까운 값으로 보정) 2단계의 AskUserQuestion을 건너뛰세요. 없으면 2단계에서 물어보세요.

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

2. **음성 전사** (zip 압축 해제 + faster-whisper(small) 전사)

**목표 처리 시간 결정**: ARGUMENTS에 이미 값이 있으면(위 "입력 파싱" 참고) 그 값을 쓰고 아래 질문은 건너뛰세요. 없으면 시작 전 사용자에게 물어보세요 (AskUserQuestion 등으로): 10분 / 20분 / 30분(기본값) 중 선택. 응답이 없으면 기본값 30분으로 진행하세요. 이 값은 실제 대기시간(wall-clock) 목표이며, 내부적으로 오디오 총 재생시간 상한으로 환산되어 적용됩니다.

```bash
python3 "$PLUGIN_ROOT/scripts/transcribe.py" "<사용자가 입력한 zip 경로>" \
  --time-budget-min <10|20|30, 기본 30> \
  --output /tmp/faqtory_audio_transcripts.json
```

- 종료 코드가 0이 아니면 사용자에게 실패를 보고하고 중단하세요 (엑셀을 생성하지 마세요). 실패 사유가 "no audio files found"(오디오 파일 없음)이면, zip 안에 통화 녹음이 아니라 스캔한 이미지/PDF 매뉴얼이 들어있는 것일 수 있으니 `faqtory-docs` 스킬을 대신 시도하라고 안내하세요.
- 결과 JSON의 `warnings` 배열에 담긴 스킵된 파일은 최종 요약에 포함하세요.
- 최초 실행 시 whisper 모델(수백 MB) 다운로드가 필요할 수 있음을 사용자에게 안내하세요.
- **이중 상한**: (1) 파일 수 상한(기본 500건, `--max-files`로 조정), (2) 목표 시간에서 환산된 오디오 재생시간 상한. 둘 중 먼저 초과되는 시점부터 나머지 파일은 전사하지 않고 `file_statuses`에 상태 `"취소"`로 기록됩니다 (원래 순서 그대로 처음 N건만 처리 — 이후는 전부 취소). 상한에 걸리면 사용자에게 몇 건이 취소됐는지, 더 처리하려면 `--time-budget-min`을 올리거나 `--max-files`를 조정해 재실행할 수 있음을 한국어로 안내하세요.
- 결과 JSON의 `file_statuses` 배열(번호는 등장 순서, `file`/`status`: 완료·실패·취소)은 5단계 엑셀 생성 시 "요약" 시트로 그대로 반영됩니다.

3. **FAQ 추출** (에이전트가 수행 — 코드 아님. 통화 건수가 많으면 서브에이전트로 병렬 처리)

`/tmp/faqtory_audio_transcripts.json`의 `recordings[]` 각 항목(통화 1건 = `text` 하나)에서 다음 규칙으로 FAQ 항목을 만드세요:

- `question1`: 대표 질문 (필수). 통화 중 고객이 실제로 묻는 표현을 최대한 그대로 반영하세요 — 지어내지 마세요. 100자를 넘을 때만 앞부분 위주로 줄이세요.
- `question2`, `question3`: 원문에 명시적 변형이 없어도 표현을 다르게 바꿔 paraphrase로 항상 채움 (각 100자 이내)
- `question4`~`question11`: 원문에 실제 근거(다른 표현의 질문)가 있는 경우에만 채움, 없으면 비움 — 지어내지 마세요
- `answer`: plaintext. 상담원의 답변을 바탕으로, 원문이 500자 이내면 그대로 사용하고 넘을 때만 원문 의미를 보존하며 500자 이내로 요약 (자르지 말고 처음부터 길이에 맞게 요약)
- `language`: `recordings[]`의 `language` 값을 그대로 사용
- `publishState`: 항상 `"unpublished"` (사람 검토 전 자동 공개 방지)
- 여러 통화에서 동일/유사한 질문은 하나로 합치세요 (중복 제거)

**병렬 처리 (통화 9건 이상일 때)**: 최종 결과는 전사 결과에 남은 순서를 그대로 유지해야 합니다. 4개 배치로 나눌 때 **반드시 원래 순서를 유지한 연속 구간으로 자르세요 — 라운드로빈 분할 금지**. 한 메시지에서 `Agent` 도구(subagent_type: general-purpose)를 4번 동시 호출해 배치마다 하나씩 위임하세요. 각 서브에이전트 프롬프트에는 (a) 위 추출 규칙 전문, (b) 해당 배치의 통화 file+text 원문(원래 순서 그대로), (c) 입력 순서를 유지한 채 결과를 `{"questions": [...], "answer": "...", "language": "...", "publishState": "unpublished"}` 형태의 JSON 배열로 만들어 `/tmp/faqtory_entries_batch_<N>.json`에 Write하라는 지시를 포함하세요. 통화가 8건 이하면 이 단계를 생략하고 에이전트가 직접 처리하세요.

각 서브에이전트 프롬프트에 다음 두 가지를 반드시 포함하세요 (실측상 가장 빠르고 정확했던 방식):

- **원문 전체를 stdout에 출력하거나 별도 정제 파일로 옮기지 말고**, 필요한 것만 targeted하게 확인하세요 — 각 통화 텍스트 길이 확인, 의심되는 통화쌍의 텍스트가 완전히 동일한지 확인하는 정도로 충분합니다. 원문 전체를 반복 출력하면 컨텍스트/토큰만 늘어나고 느려집니다.
- 중복 통화 제거는 파이썬에서 `text` 값을 `set()`으로 비교하는 등 프로그램적 완전 일치 비교로 하세요.
- 이 단계에서 만드는 모든 임시 스크립트/파일(예: 결과를 짜맞추는 헬퍼 스크립트)은 **배치 번호가 들어간 고유 파일명**(`build_entries_batch<N>.py` 등)을 쓰세요. 4개 서브에이전트가 같은 scratchpad 디렉토리를 공유하므로, `build_entries.py`처럼 일반적인 이름을 쓰면 서로 덮어쓰거나 "파일을 먼저 Read해야 함" 에러로 충돌합니다.

병렬 처리를 했다면 `/tmp/faqtory_entries_batch_1.json`부터 `_4.json`까지 배치 번호 순서대로(1→2→3→4) 이어붙여 합치세요 (각 배치 내부 순서도 유지). 배치 경계를 넘어 동일/유사한 질문이 있으면 한 번 더 병합하되, 병합 시에는 더 먼저 등장한 항목의 위치를 유지하세요. 최종 결과를 `/tmp/faqtory_entries.json`으로 저장하세요. 병렬 처리를 하지 않았다면 처음부터 이 경로에 직접 저장하세요.

`/tmp/faqtory_entries.json`을 저장한 직후, 같은 자리에서 전체 항목의 `language` 값 중 가장 많이 등장한 ISO 639-1 코드(동률이면 먼저 등장한 언어)를 `/tmp/faqtory_lang.txt`에 줄바꿈 없이 저장하세요.

추출된 FAQ가 0건이면 사용자에게 보고하고 4단계를 건너뛰세요 (빈 엑셀을 생성하지 마세요).

4. **엑셀 생성**

프로젝트 루트에 `output/bulk-fqa-from-audio/` 디렉터리를 만들고, 그 안에 `fqa_{lang}_{yyyyMMddHHmmss}.xlsx` (실행 시각 기준)로 저장하세요.

```bash
mkdir -p ./output/bulk-fqa-from-audio
TS="$(date +%Y%m%d%H%M%S)"
LANG_CODE="$(cat /tmp/faqtory_lang.txt)"
python3 "$PLUGIN_ROOT/scripts/write_excel.py" /tmp/faqtory_entries.json \
  --template "$PLUGIN_ROOT/assets/faq_upload_template_ko.xlsx" \
  --output-prefix "./output/bulk-fqa-from-audio/fqa_${LANG_CODE}_${TS}" \
  --transcript-json /tmp/faqtory_audio_transcripts.json
```

- 1,000행 초과 시 자동으로 여러 파일로 분할됩니다 (분할된 파일마다 "요약" 시트가 동일하게 포함됩니다).
- `--transcript-json`을 넘기면 2단계 결과의 `file_statuses`로 "요약" 시트(번호/파일명/상태)를 자동 생성합니다.
- 표준출력의 JSON(`{"files": [...], "count": N}`)을 파싱해 생성된 파일 목록을 확인하세요.

5. **요약 보고**

생성된 FAQ 수, 생성된 파일 목록, 스킵된 통화 수(디코딩 실패·상한 초과로 취소된 건수 포함)를 사용자에게 보고하세요. 엑셀의 "요약" 시트에서 파일별 처리 상태(완료/실패/취소)를 확인할 수 있음을 안내하세요.

# 음성 녹음 zip → FAQ 추출 스킬 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 고객 상담 통화 녹음 zip을 로컬 경로로 입력받아 faster-whisper(small)로 전사하고, 기존 `faqtory` 추출 규칙과 `write_excel.py`를 재사용해 채널톡 FAQ 일괄 등록용 엑셀을 생성하는 새 스킬 `faqtory-audio`를 추가한다.

**Architecture:** `src/scripts/transcribe.py`(신규)가 zip을 안전하게 압축 해제하고 오디오 파일별로 전사한 JSON을 만든다. 그 뒤는 기존 `src/skills/faqtory`의 3단계(에이전트 기반 FAQ 추출)~4단계(`write_excel.py`)를 그대로 재사용하며, 출력 폴더만 `bulk-fqa-from-audio/`로 분리한다.

**Tech Stack:** Python 3.9, `faster-whisper`(지연 import), `zipfile`/`tempfile`(표준 라이브러리), 기존 `openpyxl` 기반 `write_excel.py` 무수정 재사용.

## Global Constraints

- 모델 크기는 `small` 하드코딩 기본값, `--model-size` 플래그로만 오버라이드 가능 (자동 선택/폴백 로직 없음) — 스펙 "모델 / 의존성" 절.
- 화자 분리(diarization) 없음 — 통화 전체를 하나의 텍스트로 전사, Q&A 구분은 에이전트가 문맥으로 추론 — 스펙 "아키텍처" 절.
- zip 안에 오디오 파일이 하나도 없으면 0이 아닌 exit code로 즉시 실패, 엑셀 생성 안 함 — 스펙 "에러 처리" 절.
- 개별 파일 디코딩 실패는 해당 파일만 skip + warnings 기록, 나머지는 계속 처리 — 스펙 "에러 처리" 절.
- zip 압축 해제 후 임시 오디오 파일은 처리 완료 시 정리(디스크 누적 방지) — 스펙 "에러 처리" 절.
- 출력 엑셀 저장 위치는 `./bulk-fqa-from-audio/fqa_{lang}_{timestamp}.xlsx` (URL 크롤링 결과 `bulk-fqa-from-url/`과 분리) — 스펙 "아키텍처" 절.
- `src/scripts/write_excel.py`와 `src/skills/faqtory/SKILL.md`의 3단계 추출 규칙은 무수정 재사용 — 스펙 "범위" 절.
- zip 압축 해제는 zip-slip(CWE-22)을 막도록 대상 경로가 추출 디렉터리 내부인지 검증한다 — 이 프로젝트의 기존 보안 관행(`write_excel.py`의 CWE-1236 수식 인젝션 방어)과 일관되게, 사용자가 준 zip은 신뢰하지 않는 입력으로 취급한다.

---

## Task 1: `_discover_audio_files` — 오디오 파일 필터링

**Files:**
- Create: `src/scripts/transcribe.py`
- Test: `tests/test_transcribe.py`

**Interfaces:**
- Produces: `AUDIO_EXTENSIONS: set[str]`, `_discover_audio_files(extract_dir: pathlib.Path) -> list[pathlib.Path]` — 이후 모든 태스크가 이 함수로 오디오 파일 목록을 얻는다.

- [ ] **Step 1: Write the failing test**

`tests/test_transcribe.py` 새로 생성:

```python
"""Assert-based self-check for src/scripts/transcribe.py.
Run: python3 tests/test_transcribe.py
"""
import os
import sys
import tempfile
import zipfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import transcribe as tr


def test_discover_audio_files_filters_by_extension():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "call1.mp3").write_bytes(b"fake")
        (root / "call2.WAV").write_bytes(b"fake")
        (root / "notes.txt").write_text("not audio")
        sub = root / "sub"
        sub.mkdir()
        (sub / "call3.m4a").write_bytes(b"fake")

        found = tr._discover_audio_files(root)
        names = sorted(p.name for p in found)

        assert names == ["call1.mp3", "call2.WAV", "call3.m4a"]


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print(f"\n{len(tests)} tests passed.")
```

이 실행부는 `tests/test_crawl.py`와 동일한 관례(전역에서 `test_`로 시작하는 함수를 자동 수집)를 따른다. Task 2/3에서 새 `test_` 함수를 파일에 추가하기만 하면 이 블록은 그대로 자동으로 함께 실행되므로, 이후 태스크에서 이 블록을 다시 건드릴 필요는 없다.

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 tests/test_transcribe.py`
Expected: `ModuleNotFoundError: No module named 'transcribe'` (파일이 아직 없음)

- [ ] **Step 3: Write minimal implementation**

`src/scripts/transcribe.py` 새로 생성:

```python
#!/usr/bin/env python3
"""Transcribe customer-call audio recordings from a zip file for FAQ extraction.

Run: python3 src/scripts/transcribe.py <zip_path> [--model-size small] [--output PATH]
"""
import argparse
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

DEFAULT_MODEL_SIZE = "small"
AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".wma"}


def _discover_audio_files(extract_dir: Path) -> list:
    return sorted(
        p for p in extract_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in AUDIO_EXTENSIONS
    )


if __name__ == "__main__":
    pass
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 tests/test_transcribe.py`
Expected: `PASS test_discover_audio_files_filters_by_extension` followed by `1 tests passed.`

- [ ] **Step 5: Commit**

```bash
git add src/scripts/transcribe.py tests/test_transcribe.py
git commit -m "feat: add audio file discovery for faqtory-audio skill"
```

---

## Task 2: zip 안전 압축 해제 + "오디오 없음" 실패 경로

**Files:**
- Modify: `src/scripts/transcribe.py`
- Test: `tests/test_transcribe.py`

**Interfaces:**
- Consumes: `_discover_audio_files(extract_dir) -> list[Path]` (Task 1)
- Produces: `_safe_extract(zf: zipfile.ZipFile, extract_dir: Path) -> None`, `transcribe_zip(zip_path: str, model_size: str = DEFAULT_MODEL_SIZE, model=None) -> dict` — Task 3이 이 함수에 per-file 전사 루프를 채워 넣는다. 지금 단계에서는 오디오가 하나도 없으면 `RuntimeError`를 던지는 것까지만 구현한다.

- [ ] **Step 1: Write the failing tests**

`tests/test_transcribe.py`에 추가:

```python
def _make_zip(tmp_dir: Path, entries: dict) -> Path:
    zip_path = tmp_dir / "recordings.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        for name, content in entries.items():
            zf.writestr(name, content)
    return zip_path


def test_transcribe_zip_raises_when_no_audio_files():
    with tempfile.TemporaryDirectory() as tmp:
        zip_path = _make_zip(Path(tmp), {"readme.txt": "no audio here"})
        try:
            tr.transcribe_zip(str(zip_path))
            assert False, "expected RuntimeError"
        except RuntimeError as exc:
            assert "no audio files" in str(exc)


def test_transcribe_zip_rejects_zip_slip():
    with tempfile.TemporaryDirectory() as tmp:
        zip_path = Path(tmp) / "evil.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("../evil.mp3", "fake")
        try:
            tr.transcribe_zip(str(zip_path))
            assert False, "expected RuntimeError"
        except RuntimeError as exc:
            assert "unsafe zip entry" in str(exc)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 tests/test_transcribe.py`
Expected: `AttributeError: module 'transcribe' has no attribute 'transcribe_zip'`

- [ ] **Step 3: Write minimal implementation**

`src/scripts/transcribe.py`에 추가 (기존 `_discover_audio_files` 아래):

```python
def _safe_extract(zf: zipfile.ZipFile, extract_dir: Path) -> None:
    # ponytail: zip-slip guard (CWE-22) — zip entries are untrusted user input;
    # extractall() alone follows "../" paths outside extract_dir.
    resolved_root = extract_dir.resolve()
    for member in zf.namelist():
        target = (extract_dir / member).resolve()
        if not (target == resolved_root or resolved_root in target.parents):
            raise RuntimeError(f"unsafe zip entry path: {member}")
    zf.extractall(extract_dir)


def _load_model(model_size: str):
    from faster_whisper import WhisperModel
    return WhisperModel(model_size)


def transcribe_zip(zip_path: str, model_size: str = DEFAULT_MODEL_SIZE, model=None) -> dict:
    recordings, warnings = [], []
    extract_dir = Path(tempfile.mkdtemp(prefix="faqtory_audio_"))
    try:
        with zipfile.ZipFile(zip_path) as zf:
            _safe_extract(zf, extract_dir)

        audio_files = _discover_audio_files(extract_dir)
        if not audio_files:
            raise RuntimeError(f"no audio files found in {zip_path}")

        # Task 3 fills in the per-file transcription loop here.
    finally:
        shutil.rmtree(extract_dir, ignore_errors=True)

    return {"recordings": recordings, "warnings": warnings}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 tests/test_transcribe.py`
Expected: both new tests plus Task 1's test all print `PASS ...` (auto-discovered by the runner block, no edits needed there), ending with `3 tests passed.`

- [ ] **Step 5: Commit**

```bash
git add src/scripts/transcribe.py tests/test_transcribe.py
git commit -m "feat: add zip-slip guard and no-audio failure path to transcribe_zip"
```

---

## Task 3: per-file 전사 + 부분 실패 시 skip/warnings

**Files:**
- Modify: `src/scripts/transcribe.py`
- Modify: `src/requirements.txt`
- Test: `tests/test_transcribe.py`

**Interfaces:**
- Consumes: `transcribe_zip(zip_path, model_size=DEFAULT_MODEL_SIZE, model=None) -> dict` (Task 2, 이 태스크에서 루프를 채움)
- Produces: `_transcribe_one(model, path: Path) -> dict` (반환 형태: `{"file": str, "text": str, "language": str}`) — `transcribe_zip`의 `recordings` 리스트 각 항목이 이 형태를 따른다. 이후 SKILL.md(Task 5)가 이 JSON 스키마를 문서로 참조한다.

- [ ] **Step 1: Write the failing test**

`tests/test_transcribe.py`에 추가:

```python
class _StubModel:
    """Duck-types faster_whisper.WhisperModel.transcribe() for tests —
    avoids downloading the real model just to test the orchestration loop."""

    def __init__(self, behaviors: dict):
        self._behaviors = behaviors

    def transcribe(self, path):
        name = Path(path).name
        behavior = self._behaviors[name]
        if isinstance(behavior, Exception):
            raise behavior
        segments = [SimpleNamespace(text=t) for t in behavior["texts"]]
        info = SimpleNamespace(language=behavior["language"])
        return segments, info


def test_transcribe_zip_collects_text_and_skips_failed_file():
    with tempfile.TemporaryDirectory() as tmp:
        zip_path = _make_zip(Path(tmp), {
            "call_ok.mp3": "fake",
            "call_bad.wav": "fake",
        })
        stub = _StubModel({
            "call_ok.mp3": {"texts": ["안녕하세요 ", "환불 문의드립니다"], "language": "ko"},
            "call_bad.wav": ValueError("corrupt audio"),
        })

        result = tr.transcribe_zip(str(zip_path), model=stub)

        assert result["recordings"] == [
            {"file": "call_ok.mp3", "text": "안녕하세요 환불 문의드립니다", "language": "ko"}
        ]
        assert len(result["warnings"]) == 1
        assert "call_bad.wav" in result["warnings"][0]
        assert "corrupt audio" in result["warnings"][0]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 tests/test_transcribe.py`
Expected: `result["recordings"] == []` (assertion fails — loop not implemented yet)

- [ ] **Step 3: Write minimal implementation**

`src/scripts/transcribe.py`에서 `_load_model` 아래에 추가하고, `transcribe_zip`의 주석 처리된 자리를 채운다:

```python
def _transcribe_one(model, path: Path) -> dict:
    segments, info = model.transcribe(str(path))
    text = "".join(segment.text for segment in segments).strip()
    return {"file": path.name, "text": text, "language": info.language}
```

`transcribe_zip` 내부 `# Task 3 fills in...` 주석을 아래로 교체:

```python
        if model is None:
            model = _load_model(model_size)

        for path in audio_files:
            try:
                recordings.append(_transcribe_one(model, path))
            except Exception as exc:
                # ponytail: broad except is deliberate and scoped to one file —
                # faster-whisper's decode failures surface through several
                # underlying exception types (av/ffmpeg errors), so this is a
                # bounded per-item boundary catch (like crawl.py's per-page
                # PlaywrightError handling), not a top-level swallow.
                warnings.append(f"{path.name}: {exc}")
```

`src/requirements.txt`에 추가:

```
faster-whisper>=1.0
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 tests/test_transcribe.py`
Expected: `PASS test_transcribe_zip_collects_text_and_skips_failed_file` along with all prior tests, ending with `4 tests passed.`

- [ ] **Step 5: Commit**

```bash
git add src/scripts/transcribe.py tests/test_transcribe.py src/requirements.txt
git commit -m "feat: transcribe audio files with per-file failure isolation"
```

---

## Task 4: CLI 엔트리포인트 (`main`)

**Files:**
- Modify: `src/scripts/transcribe.py`

**Interfaces:**
- Consumes: `transcribe_zip(zip_path, model_size, model=None) -> dict` (Task 3)
- Produces: `main() -> int` CLI — `src/skills/faqtory-audio/SKILL.md`(Task 5)가 `python3 src/scripts/transcribe.py <zip> --output PATH` 형태로 호출한다.

크롤러(`src/scripts/crawl.py`)의 `main()`도 별도 유닛테스트 없이 수동 확인만 거치는 것이 이 저장소의 기존 관례이므로, 이 태스크도 동일하게 따른다.

- [ ] **Step 1: Write the implementation**

`src/scripts/transcribe.py`의 `if __name__ == "__main__": pass`를 아래로 교체:

```python
def main() -> int:
    parser = argparse.ArgumentParser(
        description="Transcribe customer-call recordings from a zip file."
    )
    parser.add_argument("zip_path")
    parser.add_argument("--model-size", default=DEFAULT_MODEL_SIZE)
    parser.add_argument("--output", default=None, help="Write JSON here instead of stdout")
    args = parser.parse_args()

    try:
        result = transcribe_zip(args.zip_path, args.model_size)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    output = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output)
    else:
        print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 2: Manual verification (no audio dependency needed for the error path)**

```bash
cd /Users/User/channel-faqtory
mkdir -p /tmp/faqtory_audio_manual_check && touch /tmp/faqtory_audio_manual_check/readme.txt
(cd /tmp/faqtory_audio_manual_check && zip -q ../no_audio.zip readme.txt)
python3 src/scripts/transcribe.py /tmp/no_audio.zip; echo "exit code: $?"
```

Expected: stderr `no audio files found in /tmp/no_audio.zip`, `exit code: 1`.

- [ ] **Step 3: Run full test suite to confirm no regressions**

Run: `python3 tests/test_transcribe.py && python3 tests/test_crawl.py`
Expected: all PASS lines, no tracebacks.

- [ ] **Step 4: Commit**

```bash
git add src/scripts/transcribe.py
git commit -m "feat: add CLI entrypoint for src/scripts/transcribe.py"
```

---

## Task 5: `src/skills/faqtory-audio/SKILL.md`

**Files:**
- Create: `src/skills/faqtory-audio/SKILL.md`

**Interfaces:**
- Consumes: `src/scripts/transcribe.py` CLI (Task 4) — 출력 JSON 스키마 `{"recordings": [{"file", "text", "language"}], "warnings": [...]}`; `src/scripts/write_excel.py`(기존, 무수정) — 입력 스키마 `[{"questions": [...], "answer": str, "language": str, "publishState": str}, ...]`.

이 태스크는 코드가 아니라 에이전트 instruction 문서이므로 pytest 대상이 아니다 (기존 `src/skills/faqtory/SKILL.md`도 테스트가 없다). `src/skills/faqtory/SKILL.md`의 1·3·4·5단계 문구를 그대로 가져오고 2단계만 교체한다.

- [ ] **Step 1: Write the file**

```markdown
---
name: faqtory-audio
description: 고객 상담 통화 녹음이 담긴 zip 파일 경로를 입력하면 음성을 전사해 채널톡(Channel Talk) FAQ 일괄 등록용 엑셀 파일을 생성합니다.
---

# channel-faqtory-audio

고객 상담 통화 녹음 zip 하나로 채널톡 FAQ 일괄 등록용 엑셀 파일을 자동 생성합니다.

## Instructions

**진행 상황 안내는 항상 한국어로.** 압축 해제/전사 진행, 도구 설치/환경 문제, 추출 진행, 경고 등 모든 중간 과정 메시지를 한국어로 출력하세요 (최종 요약뿐 아니라 중간 과정 전부).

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

```bash
python3 "$PLUGIN_ROOT/scripts/transcribe.py" "<사용자가 입력한 zip 경로>" --output /tmp/faqtory_audio_transcripts.json
```

- 종료 코드가 0이 아니면 사용자에게 실패를 보고하고 중단하세요 (엑셀을 생성하지 마세요).
- 결과 JSON의 `warnings` 배열에 담긴 스킵된 파일은 최종 요약에 포함하세요.
- 최초 실행 시 whisper 모델(수백 MB) 다운로드가 필요할 수 있음을 사용자에게 안내하세요.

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

병렬 처리를 했다면 `/tmp/faqtory_entries_batch_1.json`부터 `_4.json`까지 배치 번호 순서대로(1→2→3→4) 이어붙여 합치세요 (각 배치 내부 순서도 유지). 배치 경계를 넘어 동일/유사한 질문이 있으면 한 번 더 병합하되, 병합 시에는 더 먼저 등장한 항목의 위치를 유지하세요. 최종 결과를 `/tmp/faqtory_entries.json`으로 저장하세요. 병렬 처리를 하지 않았다면 처음부터 이 경로에 직접 저장하세요.

`/tmp/faqtory_entries.json`을 저장한 직후, 같은 자리에서 전체 항목의 `language` 값 중 가장 많이 등장한 ISO 639-1 코드(동률이면 먼저 등장한 언어)를 `/tmp/faqtory_lang.txt`에 줄바꿈 없이 저장하세요.

추출된 FAQ가 0건이면 사용자에게 보고하고 4단계를 건너뛰세요 (빈 엑셀을 생성하지 마세요).

4. **엑셀 생성**

프로젝트 루트에 `bulk-fqa-from-audio/` 디렉터리를 만들고, 그 안에 `fqa_{lang}_{yyyyMMddHHmmss}.xlsx` (실행 시각 기준)로 저장하세요.

```bash
mkdir -p ./bulk-fqa-from-audio
TS="$(date +%Y%m%d%H%M%S)"
LANG_CODE="$(cat /tmp/faqtory_lang.txt)"
python3 "$PLUGIN_ROOT/scripts/write_excel.py" /tmp/faqtory_entries.json \
  --template "$PLUGIN_ROOT/assets/faq_upload_template_ko.xlsx" \
  --output-prefix "./bulk-fqa-from-audio/fqa_${LANG_CODE}_${TS}"
```

- 1,000행 초과 시 자동으로 여러 파일로 분할됩니다.
- 표준출력의 JSON(`{"files": [...], "count": N}`)을 파싱해 생성된 파일 목록을 확인하세요.

5. **요약 보고**

생성된 FAQ 수, 생성된 파일 목록, 스킵된 통화 수(디코딩 실패)를 사용자에게 보고하세요.
```

- [ ] **Step 2: Commit**

```bash
git add src/skills/faqtory-audio/SKILL.md
git commit -m "feat: add faqtory-audio skill for zip-based call recording FAQ extraction"
```

---

## Task 6: README.md 문서 동기화

**Files:**
- Modify: `README.md`

**Interfaces:**
- Consumes: 없음 (문서 전용 태스크)

- [ ] **Step 1: Add install requirement**

`README.md`의 "설치 요구사항" 코드 블록을 찾아 아래처럼 한 줄 추가:

```bash
python3 -m pip install -r src/requirements.txt
python3 -m playwright install chromium
```

(faster-whisper는 `src/requirements.txt`에 이미 포함되어 있으므로 별도 설치 명령은 불필요 — `pip install -r src/requirements.txt`가 자동으로 포함. 이 스텝은 변경 없이 확인만 하고 넘어간다.)

- [ ] **Step 2: Add a new section documenting the audio skill**

"## 사용법" 절 아래, "## 동작 방식" 절 사이에 아래 섹션을 추가:

```markdown
### 음성 녹음 FAQ 추출 (`faqtory-audio`)

고객 상담 통화 녹음을 모은 zip 파일로도 FAQ 엑셀을 만들 수 있습니다. "이 zip 파일로 채널톡 FAQ 엑셀 만들어줘: <zip 경로>"처럼 요청하세요.

| 단계 | 담당 | 내용 |
|---|---|---|
| 1. 플러그인 루트 탐색 | 셸 | `faqtory`와 동일 |
| 2. 음성 전사 | `src/scripts/transcribe.py` | zip을 안전하게 압축 해제(zip-slip 방어) 후 faster-whisper(`small`)로 통화별 전사. 디코딩 실패 파일은 `warnings`에 기록 후 계속 진행. 오디오 파일이 하나도 없으면 즉시 중단, 엑셀 생성 안 함 |
| 3. FAQ 추출 | 에이전트 (코드 아님) | `faqtory`와 동일한 질문/답변 생성 규칙을 통화 transcript에 적용. 화자 분리는 하지 않으며, 문맥으로 질문/답변을 구분 |
| 4. 엑셀 생성 | `src/scripts/write_excel.py` | `faqtory`와 동일 (무수정), 저장 위치만 `bulk-fqa-from-audio/`로 분리 |
| 5. 요약 보고 | 에이전트 | 생성된 FAQ 수, 생성 파일 목록, 스킵된 통화 수 보고 |

로컬 전사이므로 API 호출 비용/횟수 제한이 없습니다. 처리 시간은 통화 길이와 CPU 성능에 비례합니다(모델을 더 정확한 것으로 바꾸고 싶으면 `--model-size medium` 등으로 오버라이드).
```

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs: document faqtory-audio skill pipeline"
```

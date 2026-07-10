# src/scripts/ 점진적 리팩터링 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **일반 TDD 계획과의 차이:** 이 계획은 신규 기능이 아니라 기존 동작을 유지하는 리팩터링이다. "실패하는 테스트를 먼저 작성"하는 대신, 이미 존재하는 58개 테스트(tests/test_*.py)를 회귀 검증망으로 사용한다. 각 태스크는 "테스트 실행(기준선 확인) → 변경 → 테스트 재실행(그린 유지) → 커밋" 순서를 따른다.

**Goal:** `src/scripts/`의 진짜 중복 로직(zip 안전 처리, macOS 부산물 필터, 페이지 상한 처리)을 공유 모듈로 통합하고, 가장 복잡한 함수(`transcribe_zip`)를 책임 단위로 쪼갠다. 동작은 1비트도 바꾸지 않는다.

**Architecture:** 기존 `src/scripts/_cli_common.py` 옆에 `src/scripts/_zip_safety.py`를 신설해 zip-slip/zip-bomb 방지와 macOS 부산물 필터를 이관한다. `transcribe.py`는 새 private 헬퍼로 쪼개되 공개 함수 시그니처(`transcribe_zip`)는 그대로 둔다. `crawl.py`는 두 곳에 흩어진 "max_pages 상한 적용" 로직을 헬퍼 하나로 합친다.

**Tech Stack:** Python 3, pytest (기존 `.venv` 그대로 사용)

## Global Constraints

- 공개 함수 시그니처(`crawl()`, `scan_docs()`, `transcribe_zip()`, `write_faq_files()`, `missing_facts()`)와 CLI 인자는 변경 금지 — 다른 스킬(SKILL.md)과 테스트가 이를 계약으로 참조한다.
- JSON 출력 스키마, 특히 `file_statuses`의 `"완료"/"실패"/"취소"` 문자열은 값 그대로 유지 — `write_excel.py`, `tests/test_write_excel.py`, 여러 `src/skills/*/SKILL.md`가 이 문자열에 의존한다.
- 각 태스크 종료 시 `source .venv/bin/activate && python3 -m pytest tests/ -q` 전체 통과(기존에 실패하던 1건 제외, 아래 "알려진 기존 실패" 참고).
- 커밋은 태스크 단위로 나눈다 (`refactor:` 타입 사용).

## 알려진 기존 실패 (리팩터링과 무관, 손대지 않음)

`tests/test_transcribe.py::test_transcribe_zip_wraps_model_load_failure` 는 현재 `.venv`에 `faster_whisper`가 실제로 설치되어 있어서 "모델을 불러올 수 없어야 한다"는 테스트 전제가 깨져 실패한다 (1 failed, 57 passed). 리팩터링 시작 전부터 있던 환경 문제이므로 각 태스크의 "그린 유지" 기준은 **57 passed, 1 known-fail**이다.

---

## 사전 분석 요약 (코드 변경 없이 조사한 결과)

### 1. 실행 흐름
- `crawl.py`: URL → Playwright로 시작 페이지 로드 → 전략(단일/페이지네이션/무한스크롤) 자동 감지 또는 지정 → 상세 페이지 병렬 조회 → JSON(`pages`, `warnings`, `strategy`).
- `scan_docs.py`: 폴더/zip → 이미지·PDF 파일 탐색(zip이면 먼저 안전하게 해제) → PDF는 20페이지 청크로 분할 → 읽기 매니페스트 JSON.
- `transcribe.py`: zip → 안전하게 해제 → 오디오 파일 탐색/그룹화(통화 1건이 조각 파일로 나뉜 경우 감지) → 시간/파일수 예산 안에서 whisper 전사 → `recordings`/`warnings`/`file_statuses` JSON.
- `write_excel.py`: FAQ 항목 JSON(+선택적으로 transcribe.py의 `file_statuses`) → 채널톡 업로드용 엑셀(1000행 단위 분할, 수식 인젝션 방지, 길이 제한).
- `verify_docs_extraction.py`: 추출 결과 JSON을 `expected_facts.json`과 대조해 핵심 사실 누락 여부 확인(회귀 게이트, pytest 대상 아님).
- `src/tools/save_log.py`: Stop 훅에서 호출되어 대화 전사를 `logs/<tool>/<session>.jsonl`로 저장.
- 공유점: `crawl.py`/`scan_docs.py`/`transcribe.py`는 모두 `_cli_common.run_and_report()`로 `RuntimeError → stderr + exit 1` 규약을 공유한다.

### 2. 하드코딩 값 분류 — 실제로는 대부분 이미 상수화되어 있음
사용자가 언급한 "문자열/숫자 상수가 여러 파일에 흩어져 있다"는 우려를 코드로 검증한 결과:

| 유형 | 실태 |
|---|---|
| 임계값 상수 (`MAX_ITEMS`, `MAX_UNCOMPRESSED_BYTES`, `PDF_CHUNK_SIZE`, `MAX_AUDIO_FILES`, `MAX_ROWS_PER_FILE`, `MAX_QUESTION_LEN`, `NAV_TIMEOUT_MS` 등) | 이미 각 파일 상단에 이름 붙은 모듈 상수로 추출돼 있고, 대부분 `ponytail:` 주석으로 값의 근거까지 적혀 있다. 파일마다 값이 다른 것(예: zip 크기 상한이 scan_docs=500MB, transcribe=10GB)은 도메인이 달라서 의도된 차이다. **하나의 공용 config.py로 합치는 것은 권장하지 않는다** — 각 상수를 쓰는 곳이 한 파일뿐이라 공유할 대상이 없고, 임포트 간접 참조만 늘어난다 (YAGNI). |
| 진짜 중복 값/로직 | `_safe_extract()` (zip-slip 방지 + 압축 해제 용량 상한)가 `scan_docs.py`와 `transcribe.py`에 사실상 동일한 코드로 복붙되어 있다 — 주석에서도 서로를 "동일한 방식"이라 언급한다. `_is_macos_resource_fork()`도 두 파일에 비슷하지만 살짝 다른 형태로 존재한다. |
| 설정값/비즈니스 규칙 혼재 | `transcribe.py`의 `"완료"/"실패"/"취소"` 문자열은 사실상 상태 enum인데 리터럴로 3곳(각 1회)에 흩어져 있고, `write_excel.py`·`tests/test_write_excel.py`·여러 `SKILL.md`가 이 정확한 문자열에 암묵적으로 의존한다. 이름 붙은 상수가 없어 오타 위험과 "이게 계약이다"라는 사실이 코드에서 드러나지 않는다. |
| 페이지 상한 적용 로직 중복 | `crawl.py`의 `_crawl_pagination()`과 `_fetch_details()`가 "남은 페이지 수 계산 → 넘으면 경고 남기고 자르기 → visited 갱신"을 거의 같은 모양으로 각각 구현한다. |

### 3. 중복 로직 / 복잡도 높은 함수
- **`transcribe_zip()`** (`src/scripts/transcribe.py:191-275`, 약 85줄) — 가장 복잡하다. 압축 해제 → 파일 탐색 → 그룹화 → 예산 선별 → 모델 로드 → `for group in to_process: for path in group: try/except` (4단 중첩) → `for group in to_skip` 순으로 8단계 책임이 한 함수에 몰려 있다.
- **`_crawl_pagination()`** / **`_fetch_details()`** (`src/scripts/crawl.py`) — 앞서 설명한 상한 적용 로직이 중복.
- **`_crawl_async()`** (`src/scripts/crawl.py:291-330`) — try 블록 안에서 정의한 `chosen` 변수를 try 밖(함수 최종 반환문)에서 참조한다. 지금은 예외 시 그 전에 return/raise하니 안전하지만, 향후 코드가 추가되면 `UnboundLocalError` 위험이 있는 구조다. 이번 계획에서는 별도 태스크로 만들 만큼 위험하지 않아 다루지 않는다 (YAGNI) — 참고로만 기록.

### 4. 동작 변경 위험이 있는 부분
- `_safe_extract` 통합: `transcribe.py`는 반복문 **안에서** 용량 초과를 즉시 감지하고, `scan_docs.py`는 전체 순회 **후** 감지한다. 결과(RuntimeError 발생 여부)는 같지만, 통합 시 두 동작 중 하나로 통일해야 한다 — early-exit(transcribe 방식)로 통일해도 관찰 가능한 차이 없음(둘 다 예외 발생 시점의 부작용이 없다). 또한 `MAX_UNCOMPRESSED_BYTES` 값 자체는 호출자별로 계속 달라야 하므로 상수가 아니라 파라미터로 넘겨야 한다.
- `_is_macos_resource_fork` 통합: `scan_docs.py`만 `.DS_Store` 이름 체크를 갖고 있다. 이 체크는 어차피 `.DS_Store`가 이미지/오디오 확장자가 아니라 상위 확장자 필터에서 걸러지므로 두 호출자 모두에 안전하게 합칠 수 있다 (behavior-preserving superset).
- 상태 문자열 상수화: 값 자체(`"완료"`, `"실패"`, `"취소"`)는 절대 바꾸지 않고 이름만 붙인다. `write_excel.py`·테스트·`SKILL.md`는 문자열 값만 보고 상수 정의는 모르므로 영향 없음.
- `transcribe_zip` 분리: 공개 시그니처와 반환 dict 구조를 그대로 유지하면 `tests/test_transcribe.py`가 블랙박스로 이미 전체 동작을 검증하므로 안전망이 충분하다. 단, 예외 처리 범위(파일 단위 vs 그룹 단위)를 쪼개면서 실수로 넓혀지지 않도록 주의.
- `crawl.py` 상한 로직 통합: 두 호출자의 경고 메시지 문자열이 다르지만(`tests/test_crawl.py`는 `"max_pages" in w`만 확인, 정확한 문구는 확인하지 않음) 최소 하나의 공통 포맷으로 합쳐도 테스트는 깨지지 않는다. 다만 `remaining <= 0`(페이지네이션 쪽)과 `remaining == 0인데 todo가 비어있지 않을 때`(상세 페이지 쪽)의 경계 조건이 미묘하게 다르므로 헬퍼 설계 시 두 케이스를 모두 커버해야 한다.

---

## Task 1: `_safe_extract`/`_is_macos_resource_fork` 공유 모듈로 통합

**Files:**
- Create: `src/scripts/_zip_safety.py`
- Modify: `src/scripts/scan_docs.py` (`_safe_extract`, `_is_macos_resource_fork` 제거하고 import)
- Modify: `src/scripts/transcribe.py` (`_safe_extract`, `_is_macos_resource_fork` 제거하고 import)
- Test: 기존 `tests/test_scan_docs.py`, `tests/test_transcribe.py` (신규 테스트 불필요 — 기존 테스트가 이미 이 함수들을 공개 API(`scan_docs`, `transcribe_zip`)를 통해 간접 검증한다)

**Interfaces:**
- Produces: `src/scripts/_zip_safety.py`
  - `is_macos_junk(path: Path) -> bool` — `.DS_Store` 이름이거나 `._`로 시작하거나 경로에 `__MACOSX`가 포함되면 True (기존 scan_docs.py 버전을 슈퍼셋으로 채택).
  - `safe_extract(zf: zipfile.ZipFile, extract_dir: Path, max_uncompressed_bytes: int) -> None` — zip-slip 방지 + 루프 안에서 즉시 용량 상한 검사(기존 transcribe.py 방식으로 통일) 후 `extractall`.

- [ ] **Step 1: 기준선 확인**

Run: `source .venv/bin/activate && python3 -m pytest tests/ -q`
Expected: `1 failed, 57 passed` (알려진 기존 실패만 남아야 함)

- [ ] **Step 2: `src/scripts/_zip_safety.py` 작성**

```python
"""scan_docs.py와 transcribe.py가 공유하는 zip 처리 안전장치.

zip 항목은 신뢰할 수 없는 사용자 입력이므로, zip-slip(CWE-22)과
zip bomb(비정상적으로 큰 압축 해제 결과)을 여기서 한 번만 방어한다.
"""
import zipfile
from pathlib import Path


def is_macos_junk(path: Path) -> bool:
    """macOS Finder가 zip 압축 시 끼워 넣는 부산물 파일(.DS_Store, ._*, __MACOSX)인지 확인한다."""
    return path.name == ".DS_Store" or path.name.startswith("._") or "__MACOSX" in path.parts


def safe_extract(zf: zipfile.ZipFile, extract_dir: Path, max_uncompressed_bytes: int) -> None:
    """zip-slip(CWE-22) 방지와 압축 해제 용량 제한을 적용한 뒤 안전하게 압축을 푼다."""
    resolved_root = extract_dir.resolve()
    total_size = 0
    for info in zf.infolist():
        target = (extract_dir / info.filename).resolve()
        if not (target == resolved_root or resolved_root in target.parents):
            raise RuntimeError(f"unsafe zip entry path: {info.filename}")
        total_size += info.file_size
        if total_size > max_uncompressed_bytes:
            raise RuntimeError(
                f"zip too large: uncompressed size exceeds {max_uncompressed_bytes} bytes"
            )
    zf.extractall(extract_dir)
```

- [ ] **Step 3: `src/scripts/scan_docs.py` 수정**

`_is_macos_resource_fork`/`_safe_extract` 함수 정의를 삭제하고, 상단 import에 추가:

```python
from _zip_safety import is_macos_junk, safe_extract
```

`_discover_files()`에서 `_is_macos_resource_fork(p)` → `is_macos_junk(p)`.
`scan_docs()`에서 `_safe_extract(zf, extract_dir)` → `safe_extract(zf, extract_dir, MAX_UNCOMPRESSED_BYTES)` (기존 `MAX_UNCOMPRESSED_BYTES = 500 * 1024 * 1024` 상수는 scan_docs.py에 그대로 남긴다).

- [ ] **Step 4: `src/scripts/transcribe.py` 수정**

`_is_macos_resource_fork`/`_safe_extract` 함수 정의를 삭제하고, 상단 import에 추가:

```python
from _zip_safety import is_macos_junk, safe_extract
```

`_discover_audio_files()`에서 `_is_macos_resource_fork(p)` → `is_macos_junk(p)`.
`transcribe_zip()`에서 `_safe_extract(zf, extract_dir)` → `safe_extract(zf, extract_dir, MAX_UNCOMPRESSED_BYTES)` (기존 `MAX_UNCOMPRESSED_BYTES = 10 * 1024**3` 상수는 transcribe.py에 그대로 남긴다).

- [ ] **Step 5: 회귀 확인**

Run: `source .venv/bin/activate && python3 -m pytest tests/test_scan_docs.py tests/test_transcribe.py -v`
Expected: scan_docs 14개 전부 통과, transcribe 16개 중 15개 통과 + 알려진 1건 실패만.

Run: `source .venv/bin/activate && python3 -m pytest tests/ -q`
Expected: `1 failed, 57 passed` (Task 시작 전과 동일 — 순수 구조 변경이므로 통과 개수가 바뀌면 회귀).

- [ ] **Step 6: 커밋**

```bash
git add src/scripts/_zip_safety.py src/scripts/scan_docs.py src/scripts/transcribe.py
git commit -m "refactor: extract shared zip-safety helpers into src/scripts/_zip_safety.py"
```

---

## Task 2: `transcribe_zip()`을 책임 단위로 분리

**Files:**
- Modify: `src/scripts/transcribe.py:191-275` (`transcribe_zip` 본문만; 시그니처·반환값 불변)
- Test: 기존 `tests/test_transcribe.py` (신규 테스트 불필요 — 공개 함수 블랙박스 테스트로 충분)

**Interfaces:**
- Produces (새 private 헬퍼, `transcribe.py` 내부):
  - `_transcribe_group(model, group: list[Path], extract_dir: Path) -> tuple[dict | None, list[str], list[dict]]` — `(recording_or_None, warnings, file_statuses)`. 그룹 안의 각 파일을 전사하고, 성공한 텍스트가 하나라도 있으면 `recording` dict를 만든다(기존 로직과 동일: `call_file` 계산, `" ".join(texts)`, `_majority_language`).
  - `_mark_skipped(group: list[Path], extract_dir: Path) -> list[dict]` — `to_skip`의 그룹 하나를 `{"file":..., "status": "취소"}` 목록으로 변환.
- Consumes: 기존 모듈 상수/함수 `_transcribe_one`, `_majority_language` (변경 없음).

- [ ] **Step 1: 기준선 확인**

Run: `source .venv/bin/activate && python3 -m pytest tests/test_transcribe.py -q`
Expected: `1 failed, 15 passed`

- [ ] **Step 2: 헬퍼 두 개 추가 (`_transcribe_one` 아래, `transcribe_zip` 위)**

```python
def _transcribe_group(model, group: list, extract_dir: Path) -> tuple:
    """그룹(통화 1건을 이루는 파일들)을 전사해 (recording, warnings, file_statuses)를 반환한다."""
    texts, languages = [], []
    warnings, file_statuses = [], []
    for path in group:
        rel = str(path.relative_to(extract_dir))
        try:
            entry = _transcribe_one(model, path, extract_dir)
            texts.append(entry["text"])
            languages.append(entry["language"])
            file_statuses.append({"file": rel, "status": "완료"})
        except Exception as exc:
            # ponytail: 넓은 except는 의도적이며 파일 하나로 범위를 한정한다 —
            # faster-whisper의 디코딩 실패는 여러 하위 예외 타입(av/ffmpeg 오류)으로
            # 나타나므로, 이는 항목 단위의 경계 처리이지 최상위에서 예외를
            # 통째로 삼키는 것이 아니다.
            warnings.append(f"{rel}: {exc}")
            file_statuses.append({"file": rel, "status": "실패"})

    if not texts:
        return None, warnings, file_statuses

    call_file = (
        str(group[0].relative_to(extract_dir))
        if len(group) == 1
        else str(group[0].parent.relative_to(extract_dir))
    )
    recording = {
        "file": call_file,
        "text": " ".join(t for t in texts if t),
        "language": _majority_language(languages),
    }
    return recording, warnings, file_statuses


def _mark_skipped(group: list, extract_dir: Path) -> list:
    """예산을 넘겨 건너뛴 그룹의 파일들을 "취소" 상태 목록으로 변환한다."""
    return [
        {"file": str(path.relative_to(extract_dir)), "status": "취소"}
        for path in group
    ]
```

- [ ] **Step 3: `transcribe_zip()` 본문에서 두 루프를 헬퍼 호출로 교체**

`for group in to_process:` 블록 전체를:

```python
        for group in to_process:
            recording, group_warnings, group_statuses = _transcribe_group(model, group, extract_dir)
            warnings.extend(group_warnings)
            file_statuses.extend(group_statuses)
            if recording is not None:
                recordings.append(recording)
```

`for group in to_skip:` 블록 전체를:

```python
        for group in to_skip:
            file_statuses.extend(_mark_skipped(group, extract_dir))
```

- [ ] **Step 4: 회귀 확인**

Run: `source .venv/bin/activate && python3 -m pytest tests/test_transcribe.py -v`
Expected: `1 failed, 15 passed` (Step 1과 동일한 개수 — 통과하던 테스트가 그대로 통과해야 함).

Run: `source .venv/bin/activate && python3 -m pytest tests/ -q`
Expected: `1 failed, 57 passed`

- [ ] **Step 5: 커밋**

```bash
git add src/scripts/transcribe.py
git commit -m "refactor: split transcribe_zip's per-group loop bodies into helpers"
```

---

## Task 3: `crawl.py` 페이지 상한 적용 로직 통합

**Files:**
- Modify: `src/scripts/crawl.py` (`_crawl_pagination`, `_fetch_details`)
- Test: 기존 `tests/test_crawl.py` (`test_crawl_respects_max_pages`, `test_max_pages_caps_pagination`가 이미 이 로직을 검증)

**Interfaces:**
- Produces: `_cap_urls(urls: list, max_pages: int, current_count: int, warnings: list, label: str) -> list` — `urls`를 `max_pages - current_count` 이하로 자르고, 잘렸으면 `warnings`에 `f"max_pages ({max_pages}) reached; stopped {label} at {stopped_at}"`를 남긴다. 빈 리스트를 넘기면 그대로 빈 리스트 반환.

- [ ] **Step 1: 기준선 확인**

Run: `source .venv/bin/activate && python3 -m pytest tests/test_crawl.py -q`
Expected: `11 passed`

- [ ] **Step 2: 헬퍼 추가 (`_fetch_details` 위)**

```python
def _cap_urls(urls: list, max_pages: int, current_count: int,
                       warnings: list, label: str) -> list:
    """urls를 max_pages 잔여 한도만큼 잘라내고, 잘렸으면 경고를 남긴다."""
    remaining = max(max_pages - current_count, 0)
    if not urls or len(urls) <= remaining:
        return urls
    stopped_at = urls[remaining] if remaining < len(urls) else urls[-1]
    warnings.append(f"max_pages ({max_pages}) reached; stopped {label} at {stopped_at}")
    return urls[:remaining]
```

- [ ] **Step 3: `_crawl_pagination()`에서 사용**

```python
    while frontier:
        batch = [u for u in frontier if u not in visited]
        if not batch:
            break
        batch = _cap_urls(batch, max_pages, len(pages), warnings, "paginating")
        if not batch:
            break
        visited.update(batch)
```

(기존의 `remaining <= 0` 조기 반환과 `len(batch) > remaining` 분기 두 개를 위 4줄로 대체한다.)

- [ ] **Step 4: `_fetch_details()`에서 사용**

```python
    todo = [u for u in urls if u not in visited]
    if not todo:
        return
    todo = _cap_urls(todo, max_pages, len(pages), warnings, "before")
    if not todo:
        return
    visited.update(todo)
```

- [ ] **Step 5: 회귀 확인**

Run: `source .venv/bin/activate && python3 -m pytest tests/test_crawl.py -v`
Expected: `11 passed` (특히 `test_crawl_respects_max_pages`, `test_max_pages_caps_pagination` 확인).

Run: `source .venv/bin/activate && python3 -m pytest tests/ -q`
Expected: `1 failed, 57 passed`

- [ ] **Step 6: 커밋**

```bash
git add src/scripts/crawl.py
git commit -m "refactor: dedupe max_pages capping logic in crawl.py into _cap_urls"
```

---

## Task 4 (선택, 낮은 우선순위): 전사 상태 문자열에 이름 붙이기

이 태스크는 위 세 개보다 이득이 작다 — 문자열 자체가 각 파일에서 1회씩만 쓰이기 때문에 DRY 문제는 아니고, 순전히 "이게 암묵적 계약이다"를 코드로 드러내는 문서화 목적이다. 필요 없다고 판단되면 건너뛰어도 된다.

**Files:**
- Modify: `src/scripts/transcribe.py` (상수 3개 추가, 리터럴 3곳 교체)

**Interfaces:**
- Produces: `STATUS_DONE = "완료"`, `STATUS_FAILED = "실패"`, `STATUS_SKIPPED = "취소"` (값 불변 — `write_excel.py`/테스트/`SKILL.md`는 문자열 값만 참조하므로 영향 없음)

- [ ] **Step 1: 기준선 확인**

Run: `source .venv/bin/activate && python3 -m pytest tests/test_transcribe.py tests/test_write_excel.py -q`
Expected: `1 failed, 28 passed`

- [ ] **Step 2: 상수 추가 (`AUDIO_EXTENSIONS` 근처)**

```python
STATUS_DONE = "완료"
STATUS_FAILED = "실패"
STATUS_SKIPPED = "취소"
```

- [ ] **Step 3: 리터럴 교체**

`_transcribe_group`(Task 2에서 만든 함수) 안의 `"status": "완료"` → `"status": STATUS_DONE`, `"status": "실패"` → `"status": STATUS_FAILED`.
`_mark_skipped` 안의 `"status": "취소"` → `"status": STATUS_SKIPPED`.

- [ ] **Step 4: 회귀 확인**

Run: `source .venv/bin/activate && python3 -m pytest tests/test_transcribe.py tests/test_write_excel.py -q`
Expected: `1 failed, 28 passed` (문자열 값이 바뀌지 않았으므로 테스트는 리터럴 비교 그대로 통과해야 함).

- [ ] **Step 5: 커밋**

```bash
git add src/scripts/transcribe.py
git commit -m "refactor: name transcribe.py's status literals as STATUS_* constants"
```

---

## Task 5: `tests/test_crawl.py` 서버 기동/종료 보일러플레이트 통합

**범위 노트:** 이 태스크는 `src/scripts/`가 아니라 `tests/test_crawl.py` 자체의 중복이다 (Global Constraints에서 다루지 않은 범위이지만, 순수 테스트 코드라 프로덕션 동작 위험이 0이므로 추가한다). `test_scan_docs.py`/`test_transcribe.py`는 이미 `tempfile.TemporaryDirectory()`(stdlib 컨텍스트 매니저)를 쓰고 있어 동일한 문제가 없다 — 확인 완료.

**문제:** 11개 테스트 함수 중 9개가 다음 4줄을 그대로 반복한다:
```python
httpd, port = _start_server()  # 또는 _start_server_dir("...")
try:
    base = f"http://127.0.0.1:{port}"
    ...
finally:
    httpd.shutdown()
```

**Files:**
- Modify: `tests/test_crawl.py`

**Interfaces:**
- Produces: `_running_server(subdir: str = "crawl_site") -> ContextManager[str]` — `with _running_server() as base:` 형태로 쓰며, 진입 시 서버를 띄워 `base` URL 문자열을 넘겨주고 종료 시 `httpd.shutdown()`을 보장한다. **pytest fixture가 아니라 `contextlib.contextmanager`로 만든다** — 이 파일은 `python3 tests/test_crawl.py`로 직접 실행하는 것도 지원해야 하므로(모듈 docstring 참고) pytest 전용 데코레이터를 쓰면 그 실행 경로가 깨진다.

- [ ] **Step 1: 기준선 확인**

Run: `source .venv/bin/activate && python3 -m pytest tests/test_crawl.py -v`
Expected: `11 passed`

- [ ] **Step 2: 컨텍스트 매니저 추가 (`_start_server` 아래)**

```python
from contextlib import contextmanager


@contextmanager
def _running_server(subdir: str = "crawl_site"):
    """서버를 띄워 base URL을 넘겨주고, 블록을 벗어나면 항상 종료한다."""
    httpd, port = _start_server_dir(subdir)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        httpd.shutdown()
```

- [ ] **Step 3: 서버를 쓰는 9개 테스트를 `with _running_server(...) as base:` 형태로 교체**

예시 (`test_crawl_follows_depth1_same_domain_and_captures_scroll_content`):

```python
def test_crawl_follows_depth1_same_domain_and_captures_scroll_content():
    # 같은 도메인의 1홉 링크만 따라가고, 타 도메인(example.com) 링크는 제외되며,
    # 스크롤로 지연 로딩되는 콘텐츠도 인식하는지 확인한다.
    with _running_server() as base:
        result = cr.crawl(f"{base}/index.html", max_pages=10)
        urls = [p["url"] for p in result["pages"]]

        assert f"{base}/index.html" in urls
        assert f"{base}/sub.html" in urls
        assert not any("example.com" in u for u in urls)
        assert len(result["pages"]) == 2

        index_page = next(p for p in result["pages"] if p["url"].endswith("index.html"))
        assert "지연 로딩된 콘텐츠" in index_page["text"]
```

나머지 8개(`test_crawl_respects_max_pages`, `test_excludes_nav_links`, `test_single_strategy_reports_strategy_field`, `test_pagination_collects_details_and_excludes_nav`, `test_infinite_expands_and_collects_details`, `test_strategy_override_forces_single_on_paginated`, `test_reveals_hidden_accordion_and_details_content`, `test_max_pages_caps_pagination`)도 동일하게 `httpd, port = _start_server[_dir](...)` + `try/finally` 블록을 `with _running_server(subdir) as base:`로 교체한다. `_start_server_dir("paginated_site")` 등 subdir 인자는 그대로 `_running_server("paginated_site")`로 옮긴다. 각 함수 본문(assert들)은 들여쓰기만 조정하고 내용은 그대로 둔다.

`test_looks_like_pagination_query_and_path`, `test_pagination_bfs_partitions_links`는 서버를 쓰지 않으므로 손대지 않는다.

- [ ] **Step 4: 이제 쓰이지 않는다면 `_start_server()` 정리**

`_start_server()`(인자 없는 래퍼)가 더 이상 직접 호출되지 않으면 삭제해도 되지만, `_running_server`가 내부적으로 `_start_server_dir`를 계속 쓰므로 `_start_server_dir`는 남긴다. 정리는 선택사항 — 애매하면 그대로 둔다(YAGNI, 실패 위험 없는 쪽 선택).

- [ ] **Step 5: 회귀 확인**

Run: `source .venv/bin/activate && python3 -m pytest tests/test_crawl.py -v`
Expected: `11 passed` (Step 1과 동일).

- [ ] **Step 6: 커밋**

```bash
git add tests/test_crawl.py
git commit -m "refactor(tests): extract _running_server context manager to dedupe server setup in test_crawl.py"
```

---

## Self-Review

- **범위 커버리지:** 사용자가 지목한 4가지 문제 중 "하드코딩 산재"는 조사 결과 대부분 이미 상수화돼 있어 실제 조치 대상은 zip 안전 로직 중복(Task 1)과 상태 문자열(Task 4)뿐이었다. "긴 함수/중첩"은 Task 2, "반복 로직"은 Task 1·3·5, "설정값과 비즈니스 규칙 혼재"는 Task 4가 다룬다. 대규모 재설계(예: 공용 config.py, 클래스화)는 의도적으로 계획에서 제외했다 — 현재 구조에 없는 문제를 만들지 않기 위함(YAGNI).
- **최초 스캔 누락 보완:** 초안은 `src/scripts/`만 훑고 `tests/`의 중복은 살피지 않았다. 사용자 지적으로 `test_crawl.py`의 서버 기동/종료 보일러플레이트(11개 중 9개 함수 반복)를 발견해 Task 5로 추가했다. `test_scan_docs.py`/`test_transcribe.py`는 이미 `tempfile.TemporaryDirectory()`를 쓰고 있어 동일 문제가 없음을 확인했다.
- **플레이스홀더 스캔:** 모든 스텝에 실제 코드/명령/기대 출력을 넣었다 — "TODO"나 "적절히 처리" 같은 표현 없음.
- **타입/시그니처 일관성:** Task 1의 `safe_extract`/`is_macos_junk`가 Task 1 이후 태스크(2, 3)에서 재사용되지 않으므로 충돌 없음. Task 2의 `_transcribe_group`/`_mark_skipped`는 Task 2 안에서만 정의·사용된다.

---

## 실행 방법 선택

계획 작성 완료, `docs/superpowers/plans/2026-07-10-scripts-refactor.md`에 저장됨. 두 가지 실행 방식 중 선택해줘:

1. **서브에이전트 기반 (권장)** — 태스크마다 새 서브에이전트를 띄워 실행하고, 태스크 사이마다 리뷰
2. **인라인 실행** — 이 세션에서 태스크를 순서대로 직접 실행, 체크포인트마다 확인받으며 진행

어느 쪽으로 진행할까?

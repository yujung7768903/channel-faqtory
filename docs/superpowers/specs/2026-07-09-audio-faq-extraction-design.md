# channel-faqtory 확장: 음성 녹음 zip → FAQ 추출 스킬

## 목적

고객 상담 통화 녹음 파일들을 담은 zip을 입력받아, 텍스트로 전사(transcribe)한 뒤 기존 `faqtory`와 동일한 규칙으로 FAQ를 추출해 채널톡 일괄 등록용 엑셀 파일을 생성한다. 기존 `faqtory`(URL 크롤링 입력)와는 별도 스킬로 분리하되, FAQ 추출 규칙과 엑셀 생성 로직은 그대로 재사용한다.

## 범위

- 신규: `src/skills/faqtory-audio/SKILL.md`, `src/scripts/transcribe.py`, `tests/test_transcribe.py`
- 재사용(무수정): `src/scripts/write_excel.py`, `src/skills/faqtory/SKILL.md`의 3단계 FAQ 추출 규칙(질문/답변 필드 구성, 중복 병합, 9건 이상 시 4-배치 서브에이전트 병렬 처리)
- 화자 분리(diarization)는 하지 않는다 — 통화 전체를 하나의 텍스트로 전사하고, 질문/답변 구분은 기존과 동일하게 에이전트가 문맥으로 추론한다.

## 입력

- 사용자가 로컬 zip 파일 경로를 직접 지정한다(URL 크롤링과 동일하게 스킬 진입 시 인자 하나로 시작).
- zip 안에는 오디오 파일(mp3/wav/m4a/ogg 등, faster-whisper의 디코딩 백엔드가 지원하는 포맷)이 여러 개 들어있다고 가정한다. 각 파일 = 통화 1건.

## 아키텍처 / 데이터 흐름

```
로컬 zip 경로
   → src/scripts/transcribe.py
       - zip을 임시 디렉터리에 압축 해제
       - 오디오 파일별로 faster-whisper(model size: small)로 전사
         → 전체 텍스트 + 감지된 언어(ISO 639-1)
       - 디코딩 실패/미지원 포맷 파일은 skip, warnings에 기록
       - 출력: /tmp/faqtory_audio_transcripts.json
   → 에이전트: FAQ 추출 (기존 faqtory 3단계 규칙 그대로 적용, 입력만 "페이지 text" 대신 "통화 transcript")
       - 통화 9건 이상이면 기존과 동일하게 4개 배치로 나눠 Agent 도구 병렬 호출
       - 통화 간 동일/유사 질문은 병합
       - 출력: /tmp/faqtory_entries.json (기존과 동일 포맷 재사용)
   → src/scripts/write_excel.py (무수정)
       - 저장 위치: ./bulk-fqa-from-audio/fqa_{lang}_{timestamp}.xlsx
       - 1,000행 초과 시 기존과 동일하게 자동 분할
```

## 출력 계약 (`transcribe.py`)

```json
{
  "recordings": [
    {"file": "call_001.mp3", "text": "...", "language": "ko"},
    ...
  ],
  "warnings": ["call_017.aac: 디코딩 실패로 스킵"]
}
```

CLI: `python3 src/scripts/transcribe.py <zip경로> [--model-size small] [--output PATH]`

- `--model-size` 기본값 `small`. 다른 크기로 바꿀 수 있게 옵션은 열어두되, 크기별 자동 선택/폴백 로직은 만들지 않는다(사용자가 필요할 때 수동 지정).

## 에러 처리 / 경계조건

- zip 안에 오디오로 인식되는 파일이 하나도 없으면 → 즉시 실패(0이 아닌 exit code), 엑셀 생성 안 함. 기존 크롤링 실패 시 처리와 동일한 패턴.
- 개별 파일 디코딩 실패 → 해당 파일만 skip, `warnings`에 파일명과 사유 기록, 나머지는 계속 처리.
- FAQ 추출 결과가 0건이면 사용자에게 보고하고 엑셀 생성 단계를 건너뛴다(기존 `faqtory`와 동일).
- 압축 해제한 임시 오디오 파일은 처리 완료 후 정리한다(디스크에 누적되지 않도록).

## 모델 / 의존성

- `faster-whisper` 라이브러리 사용, 모델 크기 `small` 하드코딩 기본값.
- 최초 실행 시 모델 다운로드(수백 MB) 필요 — 이후 로컬 캐시 재사용.
- 로컬 실행이므로 API 비용/호출 제한 없음. 처리 시간은 오디오 길이와 CPU 성능에 비례.

## 테스트

`tests/test_transcribe.py` — 프레임워크 없이 assert 기반 자가 점검 스크립트(기존 `tests/test_crawl.py`와 동일한 스타일).

- zip 압축 해제 + 오디오/비오디오 파일 필터링 로직 검증(지원 확장자만 처리 대상으로 선별되는지).
- 디코딩 실패 파일이 skip + warnings에 올바르게 기록되는지(실제 손상 파일 fixture 또는 모킹).
- faster-whisper 모델 호출 자체는 mock 처리 — 실제 모델 다운로드 없이 CI/로컬에서 빠르게 돌아가도록, 전사 로직과 파일 처리 로직을 분리해 후자만 테스트 대상으로 삼는다.
- zip에 오디오 파일이 하나도 없을 때 실패 처리(0이 아닌 exit code)를 검증하는 케이스 포함.

## 파일 구조

- `src/scripts/transcribe.py` 단일 파일(오디오 파일 발견/필터링과 전사 호출을 함수로 분리해 테스트 가능하게 구성). 400줄 초과 시 분리 검토.
- `src/skills/faqtory-audio/SKILL.md`는 기존 `src/skills/faqtory/SKILL.md`의 3단계(추출 규칙)~5단계(요약 보고)를 그대로 가져오되, 1~2단계만 "플러그인 루트 찾기 + zip 전사"로 교체한다.

## 미결 사항 (구현 중 확정)

- 손상 파일 감지 시 정확한 예외 처리 방식(faster-whisper가 던지는 예외 종류 확인 후 확정).
- 임시 전사 파일(`/tmp/faqtory_audio_transcripts.json`) 스키마의 통화별 메타데이터(파일명 외 추가 필드 필요 여부)는 구현 중 실제 데이터를 보고 판단.

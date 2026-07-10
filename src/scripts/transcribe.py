#!/usr/bin/env python3
"""FAQ 추출을 위해 zip 파일 속 고객 상담 통화 녹음을 전사(transcribe)한다.

실행: python3 src/scripts/transcribe.py <zip_path> [--model-size small] [--output PATH]
"""
import argparse
import shutil
import sys
import tempfile
import zipfile
from collections import Counter, OrderedDict
from pathlib import Path

from _cli_common import run_and_report

DEFAULT_MODEL_SIZE = "small"
AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".wma"}
# ponytail: 로컬 단일 사용자 도구 기준으로 넉넉하게 잡은 상한 — 정상적인
# 대용량 녹음 배치가 아니라, 압축 해제 시 크기가 비정상적으로 큰(zip bomb)
# 손상되거나 악의적인 zip을 막기 위한 것이다. 실사용에서 걸리면 값을 올리면 된다.
MAX_UNCOMPRESSED_BYTES = 10 * 1024**3
# ponytail: 오디오 길이와 무관하게 파일 개수 자체에 두는 확실한 상한 — 짧은
# 파일이 많아서 아래 시간 예산 안에 다 들어오더라도, 이후 FAQ 추출 에이전트
# 단계의 배치 크기를 적정 수준으로 유지하기 위함. 이 상한을 넘는 파일은
# 전사하지 않고 "취소"로 표시한다; 더 큰 규모로 돌리려면 --max-files를 올린다.
MAX_AUDIO_FILES = 500
# ponytail: CPU float32에서 faster-whisper "small" 모델 기준으로 실측한
# wall_time ≈ 0.35 × 오디오길이 (GPU/ANE 가속이 없는 일반적인 경우; 프로젝트
# 이력의 src/scripts/transcribe.py 벤치마크 참고). 파일 크기(바이트)는 비트레이트가
# 제각각이라 처리 시간을 가늠하기엔 부정확한 지표이므로, 사용자가 고른 시간
# 예산을 이 비율을 통해 오디오 길이 상한으로 환산한다. 하드웨어나 기본 모델이
# 바뀌면 다시 측정해서 값을 갱신해야 한다.
WALL_TO_AUDIO_RATIO = 0.35
TIME_BUDGET_CHOICES_MIN = (10, 20, 30)
DEFAULT_TIME_BUDGET_MIN = 30


def max_audio_seconds_for_budget(time_budget_min: int) -> float:
    """분 단위 시간 예산을, WALL_TO_AUDIO_RATIO를 이용해 오디오 길이(초) 상한으로 환산한다."""
    return time_budget_min * 60 / WALL_TO_AUDIO_RATIO


DEFAULT_MAX_AUDIO_SECONDS = max_audio_seconds_for_budget(DEFAULT_TIME_BUDGET_MIN)


def _is_macos_resource_fork(path: Path) -> bool:
    # ponytail: macOS Finder의 "압축" 기능으로 만든 zip에는 실제 파일과 같은
    # 확장자를 가지지만 오디오 내용은 없는 AppleDouble 부산물 파일
    # (__MACOSX/._name.ext, 또는 단독 ._name.ext)이 딸려 온다 — 반드시 걸러내야 한다.
    return path.name.startswith("._") or "__MACOSX" in path.parts


def _discover_audio_files(extract_dir: Path) -> list:
    """extract_dir 아래에서 오디오 확장자 파일만(macOS 부산물 제외) 찾아 정렬된 목록으로 반환한다."""
    return sorted(
        p for p in extract_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in AUDIO_EXTENSIONS
        and not _is_macos_resource_fork(p)
    )


def _probe_duration_seconds(path: Path) -> float:
    """오디오 파일의 길이(초)만 가볍게 확인한다(실제 디코딩 없이 메타데이터만 조회)."""
    # ponytail: PyAV를 이용한 메타데이터 전용 프로브(이미 faster-whisper의
    # 전이 의존성이라 새 패키지 추가 없음) — 실측 파일당 약 2ms이므로, 전사
    # 전에 발견된 모든 파일을 프로브하는 비용은 파일당 약 1.7초인 전사 비용에
    # 비하면 무시할 만하다. 읽을 수 없거나 손상된 파일은 여기서는 0초로 처리하고,
    # 실제 디코딩 실패는 _transcribe_one이 실제로 시도할 때 "실패"로 드러난다.
    try:
        import av

        with av.open(str(path)) as container:
            return (container.duration / av.time_base) if container.duration else 0.0
    except Exception:
        return 0.0


def _group_audio_files(audio_files: list) -> list:
    """통화 1건이 여러 조각 파일로 나뉜 폴더 구조를 감지해 하나의 그룹으로 묶는다."""
    # ponytail: 일부 콜 녹음 내보내기는 통화 1건을 파일 1개가 아니라, 통화ID로
    # 이름 붙은 리프 폴더 안에 발화 단위 조각 수십 개로 쪼개 놓는다(예: AI Hub류
    # 병원 콜센터 데이터셋: HOS1234567/..A001.wav, ..B001.wav, ...). 이 패턴은
    # 반복될 때만(2개 이상의 폴더가 각각 2개 이상의 파일을 가질 때) 감지한다.
    # 그래야 우연히 여러 개의 *서로 다른* 통화를 담고 있는 폴더(파일당 통화 1건인
    # 평평한/구식 레이아웃)는 여전히 파일당 녹음 1건으로 처리되어, 어느 쪽이든
    # SKILL.md의 "recordings[] 각 항목 = 통화 1건" 규약을 지킬 수 있다.
    by_dir = OrderedDict()
    for path in audio_files:
        by_dir.setdefault(path.parent, []).append(path)

    if sum(1 for files in by_dir.values() if len(files) > 1) < 2:
        return [[path] for path in audio_files]

    return [sorted(files, key=lambda p: p.name) for files in by_dir.values()]


def _select_within_budget(
    items: list,
    max_files: int,
    max_audio_seconds: float,
    duration_fn=None,
    file_count_fn=None,
) -> tuple:
    """시간/파일수 예산 안에서 처리할 항목과 넘겨서 건너뛸 항목을 나눈다."""
    # ponytail: (기존의 단순 파일수 슬라이싱처럼) 엄격한 앞/뒤 분할 방식이다 —
    # 목록 뒤쪽에서 더 작은 항목을 골라내는 대신, 예산에 맞지 않는 첫 항목에서
    # 멈춘다. 이렇게 하면 요약 시트 번호 매기기와 "처음 N건만 처리" 동작을
    # 이해하고 테스트하기 쉽게 유지할 수 있다. `items`는 오디오 파일일 수도,
    # 통화 그룹(파일 목록)일 수도 있다; duration_fn/file_count_fn은 이전 방식과
    # 호환되도록 기본값이 파일 단위다. items가 그룹이어도 max_files는 원본
    # 오디오 조각 수를 기준으로 세야 한다 — 그룹으로 묶인 통화 하나가 조각을
    # 100개 넘게 가질 수 있고, 조각 하나마다 실제 whisper.transcribe() 호출
    # 비용이 들기 때문에, 그룹 수만으로 제한하면 원래 상한이 의도한 만큼
    # 실행 시간을 억제하지 못한다.
    get_duration = duration_fn or _probe_duration_seconds
    get_file_count = file_count_fn or (lambda item: 1)
    to_process = []
    total_seconds = 0.0
    total_files = 0
    for item in items:
        if total_files >= max_files:
            break
        duration = get_duration(item)
        count = get_file_count(item)
        # 첫 항목은 그 자체로 시간/파일수 예산을 넘더라도 항상 통과시킨다.
        # 그래야 길거나 큰 녹음 하나 때문에 처리 항목이 0건이 되어 전부
        # "취소"로 끝나는 상황을 막을 수 있다.
        if to_process and (
            total_seconds + duration > max_audio_seconds
            or total_files + count > max_files
        ):
            break
        to_process.append(item)
        total_seconds += duration
        total_files += count
    return to_process, items[len(to_process):]


def _majority_language(languages: list) -> str:
    """감지된 언어 목록에서 다수결로 대표 언어를 고른다. 목록이 비어 있으면 "unknown"."""
    if not languages:
        return "unknown"
    counts = Counter(languages)
    best = max(counts.values())
    for lang in languages:
        if counts[lang] == best:
            return lang
    return "unknown"


def _safe_extract(zf: zipfile.ZipFile, extract_dir: Path) -> None:
    """zip-slip(CWE-22) 방지와 압축 해제 용량 제한을 적용한 뒤 안전하게 압축을 푼다."""
    # ponytail: zip-slip 방지 — zip 항목은 신뢰할 수 없는 사용자 입력이며,
    # extractall()만으로는 "../" 경로가 extract_dir 밖으로 빠져나가는 것을
    # 막지 못한다. 또한 zip bomb 형태의 디스크 소진을 막기 위해 압축 해제 후
    # 총 크기에도 상한을 둔다.
    resolved_root = extract_dir.resolve()
    total_size = 0
    for info in zf.infolist():
        target = (extract_dir / info.filename).resolve()
        if not (target == resolved_root or resolved_root in target.parents):
            raise RuntimeError(f"unsafe zip entry path: {info.filename}")
        total_size += info.file_size
        if total_size > MAX_UNCOMPRESSED_BYTES:
            raise RuntimeError(
                f"zip too large: uncompressed size exceeds {MAX_UNCOMPRESSED_BYTES} bytes"
            )
    zf.extractall(extract_dir)


def _load_model(model_size: str):
    """faster-whisper 모델을 로드한다(호출 시점에 import해서 필요할 때만 무거운 의존성을 불러온다)."""
    # ponytail: CPU 추론 시 int8 양자화 — float32 대비 정확도 손실은 미미한
    # 반면 연산량과 발열이 줄어든다(Mac은 CTranslate2 Metal/GPU 백엔드가 없어
    # CPU로만 돌기 때문에 이 옵션의 효과가 큼).
    from faster_whisper import WhisperModel
    return WhisperModel(model_size, compute_type="int8")


def _transcribe_one(model, path: Path, extract_dir: Path) -> dict:
    """오디오 파일 하나를 전사해 상대경로/텍스트/언어를 담은 dict로 반환한다."""
    segments, info = model.transcribe(str(path))
    text = "".join(segment.text for segment in segments).strip()
    # ponytail: faster-whisper는 (무음/잡음뿐인 오디오 등에서) 언어 감지에
    # 실패해 info.language를 None으로 남길 수 있는데, 이 경우 SKILL.md의
    # 다수결 언어 판별 단계와 출력 파일명 로직이 깨질 수 있다.
    return {
        "file": str(path.relative_to(extract_dir)),
        "text": text,
        "language": info.language or "unknown",
    }


def transcribe_zip(
    zip_path: str,
    model_size: str = DEFAULT_MODEL_SIZE,
    model=None,
    max_files: int = MAX_AUDIO_FILES,
    max_audio_seconds: float = DEFAULT_MAX_AUDIO_SECONDS,
) -> dict:
    """zip 속 통화 녹음을 모두 전사해 recordings/warnings/file_statuses를 반환하는 메인 파이프라인."""
    recordings, warnings, file_statuses = [], [], []
    extract_dir = Path(tempfile.mkdtemp(prefix="faqtory_audio_"))
    try:
        # ponytail: RuntimeError로의 경계 변환은 여기, 핵심 함수 안에서
        # 이뤄진다 — crawl.py의 PlaywrightError 처리와 같은 관례로,
        # 덕분에 main()은 항상 RuntimeError만 잡으면 된다.
        try:
            with zipfile.ZipFile(zip_path) as zf:
                _safe_extract(zf, extract_dir)
        except (FileNotFoundError, zipfile.BadZipFile) as exc:
            raise RuntimeError(f"cannot open zip {zip_path}: {exc}") from exc

        audio_files = _discover_audio_files(extract_dir)
        if not audio_files:
            raise RuntimeError(f"no audio files found in {zip_path}")

        groups = _group_audio_files(audio_files)
        to_process, to_skip = _select_within_budget(
            groups,
            max_files,
            max_audio_seconds,
            duration_fn=lambda group: sum(_probe_duration_seconds(p) for p in group),
            file_count_fn=len,
        )
        if to_skip:
            skipped_file_count = sum(len(group) for group in to_skip)
            warnings.append(
                f"{skipped_file_count} file(s) skipped: exceeds max-files cap ({max_files}) "
                f"or time-budget cap ({max_audio_seconds:.0f}s of audio)"
            )

        if model is None and to_process:
            try:
                model = _load_model(model_size)
            except Exception as exc:
                raise RuntimeError(
                    f"failed to load whisper model '{model_size}': {exc}"
                ) from exc

        for group in to_process:
            texts, languages = [], []
            for path in group:
                rel = str(path.relative_to(extract_dir))
                try:
                    entry = _transcribe_one(model, path, extract_dir)
                    texts.append(entry["text"])
                    languages.append(entry["language"])
                    file_statuses.append({"file": rel, "status": "완료"})
                except Exception as exc:
                    # ponytail: 넓은 except는 의도적이며 파일 하나로 범위를
                    # 한정한다 — faster-whisper의 디코딩 실패는 여러 하위
                    # 예외 타입(av/ffmpeg 오류)으로 나타나므로, 이는 항목
                    # 단위의 경계 처리(crawl.py의 페이지별 PlaywrightError
                    # 처리와 동일한 패턴)이지, 최상위에서 예외를 통째로
                    # 삼키는 것이 아니다.
                    warnings.append(f"{rel}: {exc}")
                    file_statuses.append({"file": rel, "status": "실패"})
            if texts:
                call_file = (
                    str(group[0].relative_to(extract_dir))
                    if len(group) == 1
                    else str(group[0].parent.relative_to(extract_dir))
                )
                recordings.append({
                    "file": call_file,
                    "text": " ".join(t for t in texts if t),
                    "language": _majority_language(languages),
                })

        for group in to_skip:
            for path in group:
                rel = str(path.relative_to(extract_dir))
                file_statuses.append({"file": rel, "status": "취소"})
    finally:
        shutil.rmtree(extract_dir, ignore_errors=True)

    return {"recordings": recordings, "warnings": warnings, "file_statuses": file_statuses}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Transcribe customer-call recordings from a zip file."
    )
    parser.add_argument("zip_path")
    parser.add_argument("--model-size", default=DEFAULT_MODEL_SIZE)
    parser.add_argument(
        "--max-files",
        type=int,
        default=MAX_AUDIO_FILES,
        help="Transcribe at most this many files; extras are marked 취소 (default: %(default)s)",
    )
    parser.add_argument(
        "--time-budget-min",
        type=int,
        choices=TIME_BUDGET_CHOICES_MIN,
        default=DEFAULT_TIME_BUDGET_MIN,
        help=(
            "Target wall-clock transcription time in minutes; converted into an "
            "audio-duration cap. Files beyond it are marked 취소 (default: %(default)s)"
        ),
    )
    parser.add_argument("--output", default=None, help="Write JSON here instead of stdout")
    args = parser.parse_args()

    return run_and_report(
        lambda: transcribe_zip(
            args.zip_path,
            args.model_size,
            max_files=args.max_files,
            max_audio_seconds=max_audio_seconds_for_budget(args.time_budget_min),
        ),
        args.output,
    )


if __name__ == "__main__":
    sys.exit(main())

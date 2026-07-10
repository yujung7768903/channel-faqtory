"""src/scripts/transcribe.py에 대한 assert 기반 자체 점검 테스트.
실행: python3 tests/test_transcribe.py
"""
import os
import sys
import tempfile
import zipfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "scripts"))
import transcribe as tr


def test_discover_audio_files_filters_by_extension():
    # 오디오 확장자만(대소문자 무관, 하위 폴더 포함) 발견하고, 관련 없는 파일(.txt)은 제외되는지 확인한다.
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


def test_discover_audio_files_skips_macos_resource_forks():
    # macOS 부산물 파일(._*, __MACOSX 하위)이 발견 목록에서 제외되는지 확인한다.
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "call1.mp3").write_bytes(b"fake")
        (root / "._call1.mp3").write_bytes(b"fake")
        macosx = root / "__MACOSX"
        macosx.mkdir()
        (macosx / "._call1.mp3").write_bytes(b"fake")

        found = tr._discover_audio_files(root)
        names = sorted(p.name for p in found)

        assert names == ["call1.mp3"]


def _make_zip(tmp_dir: Path, entries: dict) -> Path:
    """{파일명: 내용} 딕셔너리로 테스트용 recordings.zip을 생성한다."""
    zip_path = tmp_dir / "recordings.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        for name, content in entries.items():
            zf.writestr(name, content)
    return zip_path


def test_transcribe_zip_raises_when_no_audio_files():
    # 오디오 파일이 하나도 없는 zip은 RuntimeError로 실패하는지 확인한다.
    with tempfile.TemporaryDirectory() as tmp:
        zip_path = _make_zip(Path(tmp), {"readme.txt": "no audio here"})
        try:
            tr.transcribe_zip(str(zip_path))
            assert False, "expected RuntimeError"
        except RuntimeError as exc:
            assert "no audio files" in str(exc)


def test_transcribe_zip_rejects_zip_slip():
    # zip-slip 공격("../" 경로)이 담긴 zip 항목을 거부하는지 확인한다.
    with tempfile.TemporaryDirectory() as tmp:
        zip_path = Path(tmp) / "evil.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("../evil.mp3", "fake")
        try:
            tr.transcribe_zip(str(zip_path))
            assert False, "expected RuntimeError"
        except RuntimeError as exc:
            assert "unsafe zip entry" in str(exc)


def test_transcribe_zip_raises_runtime_error_for_missing_zip():
    # 존재하지 않는 zip 경로는 RuntimeError로 실패하는지 확인한다.
    try:
        tr.transcribe_zip("/nonexistent/path/to/recordings.zip")
        assert False, "expected RuntimeError"
    except RuntimeError as exc:
        assert "cannot open zip" in str(exc)


def test_transcribe_zip_raises_runtime_error_for_corrupt_zip():
    # zip 형식이 아닌 파일을 주면 RuntimeError로 실패하는지 확인한다.
    with tempfile.TemporaryDirectory() as tmp:
        bad_zip = Path(tmp) / "corrupt.zip"
        bad_zip.write_bytes(b"not actually a zip file")
        try:
            tr.transcribe_zip(str(bad_zip))
            assert False, "expected RuntimeError"
        except RuntimeError as exc:
            assert "cannot open zip" in str(exc)


def test_transcribe_zip_rejects_oversized_zip():
    # 압축 해제 후 크기가 MAX_UNCOMPRESSED_BYTES를 넘으면 거부하는지 확인한다.
    with tempfile.TemporaryDirectory() as tmp:
        zip_path = _make_zip(Path(tmp), {"call1.mp3": "x" * 1000})
        original_limit = tr.MAX_UNCOMPRESSED_BYTES
        tr.MAX_UNCOMPRESSED_BYTES = 10
        try:
            tr.transcribe_zip(str(zip_path))
            assert False, "expected RuntimeError"
        except RuntimeError as exc:
            assert "too large" in str(exc)
        finally:
            tr.MAX_UNCOMPRESSED_BYTES = original_limit


def test_transcribe_zip_wraps_model_load_failure():
    # faster_whisper 설치 여부와 무관하게 모델 로드 실패 경로를 재현한다.
    with tempfile.TemporaryDirectory() as tmp:
        zip_path = _make_zip(Path(tmp), {"call1.mp3": "fake"})
        original_load_model = tr._load_model
        tr._load_model = lambda model_size: (_ for _ in ()).throw(RuntimeError("boom"))
        try:
            tr.transcribe_zip(str(zip_path))
            assert False, "expected RuntimeError"
        except RuntimeError as exc:
            assert "failed to load whisper model" in str(exc)
        finally:
            tr._load_model = original_load_model


class _StubModel:
    """faster_whisper.WhisperModel.transcribe()를 흉내 내는 테스트용 stub —
    오케스트레이션 루프만 테스트하기 위해 실제 모델을 내려받지 않아도 되게 한다."""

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
    # 정상 파일은 텍스트를 모으고, 전사 실패 파일은 건너뛰며 경고와 "실패" 상태로 남는지 확인한다.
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
        assert result["file_statuses"] == [
            {"file": "call_bad.wav", "status": "실패"},
            {"file": "call_ok.mp3", "status": "완료"},
        ]


def test_max_audio_seconds_for_budget_uses_measured_ratio():
    # 시간 예산(분)이 WALL_TO_AUDIO_RATIO를 통해 올바른 오디오 길이 상한(초)으로 환산되는지 확인한다.
    assert tr.max_audio_seconds_for_budget(10) == 10 * 60 / tr.WALL_TO_AUDIO_RATIO
    assert tr.max_audio_seconds_for_budget(30) > tr.max_audio_seconds_for_budget(10)


def test_select_within_budget_stops_at_first_file_that_overflows():
    # 시간 예산을 넘어서는 첫 파일에서 처리를 멈추고, 나머지는 건너뛰는지 확인한다.
    files = [Path(f"call{i}.mp3") for i in range(4)]
    durations = {"call0.mp3": 10, "call1.mp3": 10, "call2.mp3": 10, "call3.mp3": 10}
    original = tr._probe_duration_seconds
    tr._probe_duration_seconds = lambda p: durations[p.name]
    try:
        to_process, to_skip = tr._select_within_budget(files, max_files=10, max_audio_seconds=25)
        assert [p.name for p in to_process] == ["call0.mp3", "call1.mp3"]
        assert [p.name for p in to_skip] == ["call2.mp3", "call3.mp3"]
    finally:
        tr._probe_duration_seconds = original


def test_select_within_budget_always_admits_first_oversized_file():
    # 첫 파일이 예산을 그 자체로 초과해도 항상 통과시켜, 결과가 0건이 되는 것을 막는지 확인한다.
    files = [Path("call0.mp3"), Path("call1.mp3")]
    durations = {"call0.mp3": 999, "call1.mp3": 1}
    original = tr._probe_duration_seconds
    tr._probe_duration_seconds = lambda p: durations[p.name]
    try:
        to_process, to_skip = tr._select_within_budget(files, max_files=10, max_audio_seconds=25)
        assert [p.name for p in to_process] == ["call0.mp3"]
        assert [p.name for p in to_skip] == ["call1.mp3"]
    finally:
        tr._probe_duration_seconds = original


def test_transcribe_zip_marks_files_beyond_max_files_as_cancelled():
    # max_files 한도를 넘는 파일은 전사하지 않고 "취소" 상태로 표시되는지 확인한다.
    with tempfile.TemporaryDirectory() as tmp:
        zip_path = _make_zip(Path(tmp), {
            "call_a.mp3": "fake",
            "call_b.mp3": "fake",
            "call_c.mp3": "fake",
        })
        stub = _StubModel({
            "call_a.mp3": {"texts": ["문의"], "language": "ko"},
            "call_b.mp3": {"texts": ["문의"], "language": "ko"},
        })

        result = tr.transcribe_zip(str(zip_path), model=stub, max_files=2)

        assert [r["file"] for r in result["recordings"]] == ["call_a.mp3", "call_b.mp3"]
        assert result["file_statuses"] == [
            {"file": "call_a.mp3", "status": "완료"},
            {"file": "call_b.mp3", "status": "완료"},
            {"file": "call_c.mp3", "status": "취소"},
        ]
        assert any("skipped" in w for w in result["warnings"])


def test_transcribe_zip_groups_segmented_call_folders_into_one_recording():
    # 통화 1건이 여러 조각 파일(폴더)로 나뉘어 있어도 하나의 recording으로 합쳐지는지 확인한다.
    with tempfile.TemporaryDirectory() as tmp:
        zip_path = _make_zip(Path(tmp), {
            "callA/turn1.wav": "fake",
            "callA/turn2.wav": "fake",
            "callB/turn1.wav": "fake",
            "callB/turn2.wav": "fake",
        })
        stub = _StubModel({
            "turn1.wav": {"texts": ["안녕하세요"], "language": "ko"},
            "turn2.wav": {"texts": ["문의드립니다"], "language": "ko"},
        })

        result = tr.transcribe_zip(str(zip_path), model=stub)

        assert result["recordings"] == [
            {"file": "callA", "text": "안녕하세요 문의드립니다", "language": "ko"},
            {"file": "callB", "text": "안녕하세요 문의드립니다", "language": "ko"},
        ]
        assert result["file_statuses"] == [
            {"file": "callA/turn1.wav", "status": "완료"},
            {"file": "callA/turn2.wav", "status": "완료"},
            {"file": "callB/turn1.wav", "status": "완료"},
            {"file": "callB/turn2.wav", "status": "완료"},
        ]


def test_group_audio_files_keeps_lone_multi_file_folder_flat():
    # 여러 파일을 가진 폴더가 하나뿐이면(반복 패턴이 아니면) 그룹으로 묶지 않고
    # 파일별로 그대로 두는지 확인한다.
    files = [Path("root/call_a.mp3"), Path("root/call_b.mp3"), Path("root/call_c.mp3")]
    groups = tr._group_audio_files(files)
    assert groups == [[f] for f in files]


def test_select_within_budget_caps_raw_files_across_groups_not_group_count():
    # 그룹으로 묶인 통화 하나가 조각을 여러 개 가질 수 있다; max_files는 그룹 수가
    # 아니라 전체 조각(whisper 호출) 수를 기준으로 제한해야 한다. 그렇지 않으면
    # 거대한 그룹 몇 개만으로 시간 예산을 눈치채지 못하고 초과할 수 있다.
    groups = [[Path(f"call1/t{i}.wav") for i in range(150)], [Path(f"call2/t{i}.wav") for i in range(150)]]
    original = tr._probe_duration_seconds
    tr._probe_duration_seconds = lambda p: 0.0
    try:
        to_process, to_skip = tr._select_within_budget(
            groups, max_files=200, max_audio_seconds=1e9,
            duration_fn=lambda g: sum(tr._probe_duration_seconds(p) for p in g),
            file_count_fn=len,
        )
        assert to_process == [groups[0]]
        assert to_skip == [groups[1]]
    finally:
        tr._probe_duration_seconds = original


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print(f"\n{len(tests)} tests passed.")

"""Assert-based self-check for scripts/transcribe.py.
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


def test_discover_audio_files_skips_macos_resource_forks():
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


def test_transcribe_zip_raises_runtime_error_for_missing_zip():
    try:
        tr.transcribe_zip("/nonexistent/path/to/recordings.zip")
        assert False, "expected RuntimeError"
    except RuntimeError as exc:
        assert "cannot open zip" in str(exc)


def test_transcribe_zip_raises_runtime_error_for_corrupt_zip():
    with tempfile.TemporaryDirectory() as tmp:
        bad_zip = Path(tmp) / "corrupt.zip"
        bad_zip.write_bytes(b"not actually a zip file")
        try:
            tr.transcribe_zip(str(bad_zip))
            assert False, "expected RuntimeError"
        except RuntimeError as exc:
            assert "cannot open zip" in str(exc)


def test_transcribe_zip_rejects_oversized_zip():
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
    # faster_whisper isn't installed in the test env, so calling without a
    # stub model reproduces the "model unavailable / can't load" path.
    with tempfile.TemporaryDirectory() as tmp:
        zip_path = _make_zip(Path(tmp), {"call1.mp3": "fake"})
        try:
            tr.transcribe_zip(str(zip_path))
            assert False, "expected RuntimeError"
        except RuntimeError as exc:
            assert "failed to load whisper model" in str(exc)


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


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print(f"\n{len(tests)} tests passed.")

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


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print(f"\n{len(tests)} tests passed.")

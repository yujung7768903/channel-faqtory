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


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print(f"\n{len(tests)} tests passed.")

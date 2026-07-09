#!/usr/bin/env python3
"""Transcribe customer-call audio recordings from a zip file for FAQ extraction.

Run: python3 scripts/transcribe.py <zip_path> [--model-size small] [--output PATH]
"""
import argparse
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

from _cli_common import run_and_report

DEFAULT_MODEL_SIZE = "small"
AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".wma"}
# ponytail: generous cap for a local single-user tool — guards against a
# corrupt/malicious zip claiming a huge uncompressed size (zip bomb), not
# against legitimate large recording batches. Raise if real usage hits it.
MAX_UNCOMPRESSED_BYTES = 10 * 1024**3


def _is_macos_resource_fork(path: Path) -> bool:
    # ponytail: zips built via macOS Finder "Compress" carry AppleDouble
    # sidecar files (__MACOSX/._name.ext, or bare ._name.ext) that share the
    # real file's extension but contain no audio — must be excluded here.
    return path.name.startswith("._") or "__MACOSX" in path.parts


def _discover_audio_files(extract_dir: Path) -> list:
    return sorted(
        p for p in extract_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in AUDIO_EXTENSIONS
        and not _is_macos_resource_fork(p)
    )


def _safe_extract(zf: zipfile.ZipFile, extract_dir: Path) -> None:
    # ponytail: zip-slip guard (CWE-22) — zip entries are untrusted user input;
    # extractall() alone follows "../" paths outside extract_dir. Also caps
    # total uncompressed size against zip-bomb style disk exhaustion.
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
    from faster_whisper import WhisperModel
    return WhisperModel(model_size)


def _transcribe_one(model, path: Path, extract_dir: Path) -> dict:
    segments, info = model.transcribe(str(path))
    text = "".join(segment.text for segment in segments).strip()
    # ponytail: faster-whisper can fail to detect a language (e.g. silence/
    # noise-only audio) and leave info.language as None, which would break
    # SKILL.md's majority-vote language step and the output filename.
    return {
        "file": str(path.relative_to(extract_dir)),
        "text": text,
        "language": info.language or "unknown",
    }


def transcribe_zip(zip_path: str, model_size: str = DEFAULT_MODEL_SIZE, model=None) -> dict:
    recordings, warnings = [], []
    extract_dir = Path(tempfile.mkdtemp(prefix="faqtory_audio_"))
    try:
        # ponytail: boundary translation to RuntimeError happens here, in the
        # core function — same convention as crawl.py's PlaywrightError
        # handling — so main() only ever needs to catch RuntimeError.
        try:
            with zipfile.ZipFile(zip_path) as zf:
                _safe_extract(zf, extract_dir)
        except (FileNotFoundError, zipfile.BadZipFile) as exc:
            raise RuntimeError(f"cannot open zip {zip_path}: {exc}") from exc

        audio_files = _discover_audio_files(extract_dir)
        if not audio_files:
            raise RuntimeError(f"no audio files found in {zip_path}")

        if model is None:
            try:
                model = _load_model(model_size)
            except Exception as exc:
                raise RuntimeError(
                    f"failed to load whisper model '{model_size}': {exc}"
                ) from exc

        for path in audio_files:
            try:
                recordings.append(_transcribe_one(model, path, extract_dir))
            except Exception as exc:
                # ponytail: broad except is deliberate and scoped to one file —
                # faster-whisper's decode failures surface through several
                # underlying exception types (av/ffmpeg errors), so this is a
                # bounded per-item boundary catch (like crawl.py's per-page
                # PlaywrightError handling), not a top-level swallow.
                warnings.append(f"{path.relative_to(extract_dir)}: {exc}")
    finally:
        shutil.rmtree(extract_dir, ignore_errors=True)

    return {"recordings": recordings, "warnings": warnings}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Transcribe customer-call recordings from a zip file."
    )
    parser.add_argument("zip_path")
    parser.add_argument("--model-size", default=DEFAULT_MODEL_SIZE)
    parser.add_argument("--output", default=None, help="Write JSON here instead of stdout")
    args = parser.parse_args()

    return run_and_report(
        lambda: transcribe_zip(args.zip_path, args.model_size), args.output
    )


if __name__ == "__main__":
    sys.exit(main())

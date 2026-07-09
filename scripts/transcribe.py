#!/usr/bin/env python3
"""Transcribe customer-call audio recordings from a zip file for FAQ extraction.

Run: python3 scripts/transcribe.py <zip_path> [--model-size small] [--output PATH]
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


def _transcribe_one(model, path: Path) -> dict:
    segments, info = model.transcribe(str(path))
    text = "".join(segment.text for segment in segments).strip()
    return {"file": path.name, "text": text, "language": info.language}


def transcribe_zip(zip_path: str, model_size: str = DEFAULT_MODEL_SIZE, model=None) -> dict:
    recordings, warnings = [], []
    extract_dir = Path(tempfile.mkdtemp(prefix="faqtory_audio_"))
    try:
        with zipfile.ZipFile(zip_path) as zf:
            _safe_extract(zf, extract_dir)

        audio_files = _discover_audio_files(extract_dir)
        if not audio_files:
            raise RuntimeError(f"no audio files found in {zip_path}")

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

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


if __name__ == "__main__":
    pass

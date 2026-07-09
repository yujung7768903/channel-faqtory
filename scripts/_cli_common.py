"""Shared CLI plumbing for faqtory scripts (crawl.py, transcribe.py).

Both scripts run a `RuntimeError`-raising pipeline function and either print
the JSON result or write it to --output. This module holds that shared shape
so each script only defines its own argparse flags and pipeline call.
"""
import json
import sys
from typing import Callable, Optional


def run_and_report(fn: Callable[[], dict], output_path: Optional[str]) -> int:
    try:
        result = fn()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    output = json.dumps(result, ensure_ascii=False, indent=2)
    if output_path:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(output)
    else:
        print(output)
    return 0

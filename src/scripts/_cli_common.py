"""faqtory 스크립트(crawl.py, transcribe.py)가 공유하는 CLI 처리 로직.

두 스크립트 모두 `RuntimeError`를 던질 수 있는 파이프라인 함수를 실행하고,
결과 JSON을 출력하거나 --output 경로에 파일로 저장한다. 이 공통 동작을
이 모듈에 모아두어, 각 스크립트는 자신만의 argparse 플래그와 파이프라인
호출만 정의하면 되도록 한다.
"""
import json
import sys
from typing import Callable, Optional


def run_and_report(fn: Callable[[], dict], output_path: Optional[str]) -> int:
    # fn()이 RuntimeError를 던지면 사용자에게 보여줄 오류로 간주하고 stderr에 출력한다.
    try:
        result = fn()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    # 결과 JSON을 --output 경로가 있으면 파일로 저장하고, 없으면 표준출력으로 내보낸다.
    output = json.dumps(result, ensure_ascii=False, indent=2)
    if output_path:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(output)
    else:
        print(output)
    return 0

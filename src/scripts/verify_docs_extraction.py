#!/usr/bin/env python3
"""faqtory-docs 추출 결과가 tests/fixtures/faqtory_docs/expected_facts.json에 정의된
핵심 사실(날짜 경계·법조문·인용 판례 등)을 원문 그대로 보존했는지 확인한다.

SKILL.md 4단계(FAQ 추출) 프롬프트를 고칠 때, 픽스처 이미지로 스킬을 실제로 한 번
돌려 /tmp/faqtory_entries.json을 만든 뒤 이 스크립트로 회귀를 점검한다. 에이전트
(LLM) 호출이 필요해 pytest로 자동 실행하지 않는다 — tests/test_verify_docs_extraction.py는
아래 missing_facts()의 매칭 로직만 별도로 단위 테스트한다.

실행: python3 src/scripts/verify_docs_extraction.py /tmp/faqtory_entries.json \
        --facts tests/fixtures/faqtory_docs/expected_facts.json
"""
import argparse
import json
import sys


def missing_facts(entries: list, facts: list) -> list:
    """각 fact의 must_contain 문구가 entries 중 하나의 answer에 그대로 들어있는지 확인해,
    누락된 fact만 반환한다 (빈 리스트면 전부 통과)."""
    haystack = "\n".join(e.get("answer", "") for e in entries)
    return [f for f in facts if f["must_contain"] not in haystack]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Check that extracted FAQ answers preserve boundary-sensitive facts verbatim."
    )
    parser.add_argument("entries_json", help="/tmp/faqtory_entries.json 등 추출 결과 경로")
    parser.add_argument("--facts", required=True, help="expected_facts.json 경로")
    args = parser.parse_args()

    with open(args.entries_json, encoding="utf-8") as f:
        entries = json.load(f)
    with open(args.facts, encoding="utf-8") as f:
        facts = json.load(f)

    missing = missing_facts(entries, facts)
    for fact in facts:
        status = "실패" if fact in missing else "통과"
        print(f"[{status}] {fact['description']} (\"{fact['must_contain']}\")")

    if missing:
        print(f"\n{len(missing)}/{len(facts)}건 누락 — SKILL.md 4단계 추출 규칙을 확인하세요.", file=sys.stderr)
        return 1
    print(f"\n{len(facts)}/{len(facts)}건 통과.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

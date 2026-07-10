"""src/scripts/verify_docs_extraction.py의 missing_facts()에 대한 assert 기반 자체 점검 테스트.
실행: python3 tests/test_verify_docs_extraction.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "scripts"))
from verify_docs_extraction import missing_facts


def test_missing_facts_empty_when_all_present():
    entries = [{"answer": "출국 다음날부터 입국 전날까지 공소시효가 정지된다."}]
    facts = [
        {"description": "기산점", "must_contain": "출국 다음날"},
        {"description": "종기", "must_contain": "입국 전날"},
    ]
    assert missing_facts(entries, facts) == []


def test_missing_facts_flags_paraphrased_boundary():
    # 실제로 잡았던 회귀: "출국 다음날"이 "출국한 날"로 의역되면 하루가 어긋난다.
    entries = [{"answer": "출국한 날부터 입국하는 날까지 공소시효가 정지된다."}]
    facts = [{"description": "기산점", "must_contain": "출국 다음날"}]
    assert missing_facts(entries, facts) == facts


def test_missing_facts_searches_across_all_entries():
    entries = [
        {"answer": "관련 없는 답변"},
        {"answer": "대법원 2019도5925 판결에 따르면..."},
    ]
    facts = [{"description": "판례 인용", "must_contain": "2019도5925"}]
    assert missing_facts(entries, facts) == []


def test_missing_facts_handles_entries_without_answer_key():
    entries = [{"question1": "질문만 있고 answer 키가 없음"}]
    facts = [{"description": "기산점", "must_contain": "출국 다음날"}]
    assert missing_facts(entries, facts) == facts


if __name__ == "__main__":
    test_missing_facts_empty_when_all_present()
    test_missing_facts_flags_paraphrased_boundary()
    test_missing_facts_searches_across_all_entries()
    test_missing_facts_handles_entries_without_answer_key()
    print("all tests passed")

#!/bin/sh
# PostToolUse hook: after an Edit/Write touches src/skills/faqtory-docs/SKILL.md,
# src/scripts/scan_docs.py, or src/scripts/verify_docs_extraction.py, run the
# verify_docs_extraction fixture's matching-logic tests so a broken/weakened
# extraction rule doesn't slip through unnoticed.
#
# Note: this only proves the *checker* still works (tests/test_verify_docs_extraction.py,
# tests/test_scan_docs.py). It can't re-verify the actual fixture image against
# tests/fixtures/faqtory_docs/expected_facts.json — that needs an agent to
# re-read the image via src/scripts/verify_docs_extraction.py, which a hook can't do.
set -u

ROOT="${CLAUDE_PROJECT_DIR:-$(cd "$(dirname "$0")/../.." && pwd)}"

file_path="$(jq -r '.tool_input.file_path // empty' 2>/dev/null)"

case "$file_path" in
  */src/skills/faqtory-docs/SKILL.md|*/src/scripts/scan_docs.py|*/src/scripts/verify_docs_extraction.py) ;;
  *) exit 0 ;;
esac

cd "$ROOT" || exit 0

PYTHON=""
for candidate in "$ROOT/.venv/bin/python3" python3 python py; do
  if "$candidate" -c "" >/dev/null 2>&1; then
    PYTHON="$candidate"
    break
  fi
done
[ -z "$PYTHON" ] && exit 0

output="$("$PYTHON" -m pytest tests/test_verify_docs_extraction.py tests/test_scan_docs.py -q 2>&1)"
[ $? -eq 0 ] && exit 0

jq -n --arg out "$output" '{
  decision: "block",
  reason: ($out + "\n\n리마인더: 픽스처 기반 전체 검증(src/scripts/verify_docs_extraction.py vs tests/fixtures/faqtory_docs/)은 이미지 읽기가 필요해 에이전트가 직접 한 번 더 돌려야 합니다.")
}'

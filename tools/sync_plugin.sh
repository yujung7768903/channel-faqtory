#!/bin/sh
# PostToolUse hook: sync this project's plugin source into the installed
# Claude Code plugin cache so /faqtory runs the latest code without a manual
# reinstall. Reads the hook JSON on stdin and only syncs when the edited file
# is under a plugin source dir. Always exits 0 so it never blocks an edit.
#
# Note: code files (scripts/) are re-read on each /faqtory run, so they take
# effect immediately. SKILL.md text is loaded into context at plugin-load
# time, so run /reload-plugins after editing it.
set -u

ROOT="${CLAUDE_PROJECT_DIR:-$(cd "$(dirname "$0")/.." && pwd)}"

# Read hook stdin (JSON with tool_input.file_path). Best-effort, no jq.
input="$(cat 2>/dev/null || true)"

# Only sync when the edited path touches a plugin source dir.
case "$input" in
  */scripts/*|*/skills/*|*/assets/*|*.claude-plugin*|*.codex-plugin*) ;;
  *) exit 0 ;;
esac

for cache in "$HOME"/.claude/plugins/cache/*/channel-faqtory/*/ ; do
  [ -d "$cache" ] || continue
  for sub in scripts skills assets .claude-plugin .codex-plugin; do
    [ -e "$ROOT/$sub" ] || continue
    mkdir -p "$cache/$sub" 2>/dev/null || true
    cp -R "$ROOT/$sub/." "$cache/$sub/" 2>/dev/null || true
  done
done
exit 0

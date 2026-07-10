#!/usr/bin/env python3
"""Stop 훅 헬퍼: AI 채팅 전사(transcript)를 제출물의 logs/ 폴더에 저장한다.

Claude Code / Codex의 Stop 훅에 의해 매 턴 종료 후 자동으로 호출된다.
출력: logs/<tool>/<session_id>.jsonl (tool = claude-code | codex).
이 파일을 직접 실행하거나 수정할 필요는 없다.
"""
import argparse
import json
import os
import shutil
import sys

_CODEX_CONV_EVENTS = ("user_message", "agent_message")
_CODEX_SYSTEM_PREFIXES = ("<permissions", "<environment_context", "<user_instructions")


def _content_text(content) -> str:
    """message content(문자열 또는 블록 목록)에서 대화 텍스트만 추출한다.

    tool_use/tool_result/thinking 블록은 무시하므로, 그런 블록만 담은 줄은
    ""를 반환한다(결국 버려진다). 어떤 줄이 실제 대화인지 판단하는 데 쓰인다.
    """
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = [b["text"] for b in content
                 if isinstance(b, dict) and b.get("type") == "text"
                 and isinstance(b.get("text"), str)]
        return "\n".join(parts).strip()
    return ""


def _claude_has_text(obj) -> bool:
    """claude-code 줄이 실제 대화 텍스트를 담은 user/assistant 턴이면 True.

    isMeta 줄은 건너뛴다: claude-code는 슬래시 명령 출력(예: /context), 로컬
    명령 stdout, 시스템 리마인더를 isMeta=true가 붙은 user 메시지로 주입하는데,
    이들은 실제 대화가 아니고 크기가 클 수도 있다(/context 덤프는 약 17KB).
    """
    if not isinstance(obj, dict) or obj.get("type") not in ("user", "assistant"):
        return False
    if obj.get("isMeta"):
        return False
    message = obj.get("message")
    return isinstance(message, dict) and bool(_content_text(message.get("content")))


def _codex_has_event_text(obj) -> bool:
    """codex 줄이 텍스트를 가진 user_message/agent_message 이벤트면 True."""
    if not isinstance(obj, dict) or obj.get("type") != "event_msg":
        return False
    payload = obj.get("payload")
    if not isinstance(payload, dict) or payload.get("type") not in _CODEX_CONV_EVENTS:
        return False
    message = payload.get("message")
    return isinstance(message, str) and bool(message.strip())


def _codex_has_response_text(obj) -> bool:
    """codex response_item이 대화 텍스트를 담고 있으면 True(event_msg가 없을 때의 대안 경로)."""
    if not isinstance(obj, dict) or obj.get("type") != "response_item":
        return False
    payload = obj.get("payload")
    if not isinstance(payload, dict) or payload.get("role") not in ("user", "assistant"):
        return False
    text = _content_text(payload.get("content"))
    return bool(text) and not text.lstrip().startswith(_CODEX_SYSTEM_PREFIXES)


def slim_transcript(raw: str, tool: str):
    """전사(transcript)에서 대화에 해당하는 줄만 원본 그대로 JSONL로 남긴다.

    user/assistant 대화 텍스트를 담지 않은 줄(도구 호출/결과, 생각/추론,
    세션 메타데이터, 스킬 목록 등)은 버린다. 남기는 줄은 원본 JSONL 줄을
    그대로 유지하므로, 출력도 원본 스키마상 유효한 JSONL로 남는다.
    파싱 가능한 줄이 하나도 없거나 대화 줄을 찾지 못하면 None을 반환해서,
    호출자가 전사 파일을 그대로 복사하는 방식으로 대체하게 한다. 파싱할 수
    없는 줄은 건너뛴다.
    """
    pairs, any_parsed = [], False
    for line in raw.split("\n"):
        s = line.strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
        except (ValueError, TypeError):
            continue
        any_parsed = True
        pairs.append((line, obj))
    if not any_parsed:
        return None
    if tool == "codex":
        kept = [line for line, obj in pairs if _codex_has_event_text(obj)]
        if not kept:                            # 대안: response_item (event_msg가 없는 경우)
            kept = [line for line, obj in pairs if _codex_has_response_text(obj)]
    else:
        kept = [line for line, obj in pairs if _claude_has_text(obj)]
    if not kept:
        return None
    return "\n".join(kept) + "\n"


def main() -> int:
    # stdout에는 절대 쓰지 않는다 — Codex는 Stop 훅의 stdout을 결정(decision)으로 파싱한다.
    # 로깅 실패가 참가자의 세션을 막지 않도록 항상 0을 반환한다.
    parser = argparse.ArgumentParser()
    parser.add_argument("--tool", required=True, choices=["claude-code", "codex"])
    args = parser.parse_args()

    try:
        payload = json.load(sys.stdin)
    except Exception as exc:  # noqa: BLE001 - non-fatal
        print(f"save_log: failed to parse stdin JSON: {exc}", file=sys.stderr)
        return 0

    transcript_path = payload.get("transcript_path")
    cwd = payload.get("cwd") or os.getcwd()
    session_id = payload.get("session_id") or "session"

    if not transcript_path or not os.path.isfile(transcript_path):
        print(
            f"save_log: transcript_path missing or not a file: {transcript_path!r}",
            file=sys.stderr,
        )
        return 0

    safe_session = os.path.basename(str(session_id))
    if safe_session in ("", ".", ".."):
        safe_session = "session"
    dest_dir = os.path.join(cwd, "logs", args.tool)
    dest = os.path.join(dest_dir, f"{safe_session}.jsonl")

    # 대화 줄만 저장한다; 조금이라도 불확실하면 원본을 그대로 복사하는 쪽으로 대체한다.
    try:
        os.makedirs(dest_dir, exist_ok=True)
        with open(transcript_path, encoding="utf-8", errors="replace") as fh:
            raw = fh.read()
        slim = slim_transcript(raw, args.tool)
        if slim is None:
            shutil.copyfile(transcript_path, dest)
        else:
            with open(dest, "w", encoding="utf-8") as out:
                out.write(slim)
    except Exception as exc:  # noqa: BLE001 - non-fatal
        print(f"save_log: trim failed, copying verbatim: {exc}", file=sys.stderr)
        try:
            os.makedirs(dest_dir, exist_ok=True)
            shutil.copyfile(transcript_path, dest)
        except Exception as exc2:  # noqa: BLE001 - non-fatal
            print(f"save_log: copy failed: {exc2}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    sys.exit(main())
